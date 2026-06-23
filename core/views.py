import json
import random
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required, user_passes_test
from django.views.decorators.csrf import ensure_csrf_cookie
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth import login
from django.contrib.auth.models import User
from .models import Categoria, Pergunta, Opcao, HistoricoQuiz, Gabinete, Equipe, RespostaRespondida   # noqa: E501
from django.db import models
from django.utils import timezone
from datetime import timedelta
from django.contrib import messages  # noqa

# --- FUNÇÃO AUXILIAR DE PERMISSÃO ---


def e_organizador(user):
    """Verifica se o usuário pertence à equipe organizadora (Staff)."""
    return user.is_staff


# --- VIEWS DE AUTENTICAÇÃO, CADASTRO E ESCOPO ---

def cadastrar_usuario(request):
    """View para o cadastro de novos servidores
    vinculados a Gabinetes e Equipes."""
    if request.user.is_authenticated:
        return redirect('core:home')

    gabinetes = Gabinete.objects.all()

    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        gabinete_id = request.POST.get('gabinete')
        equipe_id = request.POST.get('equipe')

        if form.is_valid():
            user = form.save()

            # O perfil é gerado pelo Signal, aqui populamos os dados de escopo
            perfil = user.perfil
            if gabinete_id:
                perfil.gabinete_id = gabinete_id
            if equipe_id:
                perfil.equipe_id = equipe_id
            perfil.save()

            login(request, user)
            return redirect('core:home')
    else:
        form = UserCreationForm()

    return render(request, 'core/cadastro.html', {'form': form, 'gabinetes': gabinetes})  # noqa: E501


def carregar_equipes_api(request):
    """Endpoint para o Select dinâmico de equipes
    baseado no gabinete no front-end."""
    gabinete_id = request.GET.get('gabinete_id')
    equipes = Equipe.objects.filter(gabinete_id=gabinete_id).values('id', 'nome')  # noqa: E501
    return JsonResponse(list(equipes), safe=False)


# --- VIEWS DE GESTÃO DESCENTRALIZADA (EXCLUSIVA DE ORGANIZADORES) ---

@login_required
@user_passes_test(e_organizador)
def gestao_gabinete(request):
    meu_gabinete = request.user.perfil.gabinete
    membros = User.objects.filter(perfil__gabinete=meu_gabinete, is_superuser=False).select_related('perfil', 'perfil__equipe')  # noqa: E501

    # Adicionamos essa linha para listar as equipes na mesma tela de gestão
    equipes = Equipe.objects.filter(gabinete=meu_gabinete)

    return render(request, 'core/gestao_gabinete.html', {
        'membros': membros,
        'gabinete': meu_gabinete,
        'equipes': equipes  # Enviando para o HTML
    })


@login_required
@user_passes_test(e_organizador)
def alternar_organizador(request, usuario_id):
    """Promove ou remove o status de organizador
    (is_staff) de um membro do próprio gabinete."""
    meu_gabinete = request.user.perfil.gabinete
    usuario_alvo = get_object_or_404(User, id=usuario_id)

    # Trava de Segurança Cruscial: impede manipulação
    # de usuários de outros gabinetes
    if usuario_alvo.perfil.gabinete != meu_gabinete:
        return JsonResponse({'erro': 'Ação não permitida. Usuário pertence a outro gabinete.'}, status=403)  # noqa: E501

    # Inverte o status de organizador
    usuario_alvo.is_staff = not usuario_alvo.is_staff
    usuario_alvo.save()

    return redirect('core:gestao_gabinete')


# --- VIEWS DO JOGO (QUIZ ISOLADO) ---

@login_required
@ensure_csrf_cookie
def home_quiz(request):
    """Renderiza a página inicial com as categorias do gabinete + globais."""
    meu_gabinete = request.user.perfil.gabinete
    # Filtra categorias do próprio
    # gabinete ou que sejam globais (gabinete__isnull=True)
    categorias = Categoria.objects.filter(models.Q(gabinete=meu_gabinete) | models.Q(gabinete__isnull=True))  # noqa: E501
    return render(request, 'core/home.html', {'categorias': categorias})


@login_required
def tela_jogar_quiz(request):
    """Renderiza o palco do jogo onde o
    JavaScript assume o controle via API."""
    category_id = request.GET.get('categoria')
    quantidade = request.GET.get('quantidade', 5)

    context = {
        'categoria_id': category_id,
        'quantidade': quantidade
    }
    return render(request, 'core/jogar.html', context)


# --- ENDPOINTS DA API DO QUIZ (COM FILTRO DE GABINETE) ---

@login_required
def obter_perguntas_api(request):
    """Retorna as perguntas aleatórias e isoladas pertencentes
    APENAS ao gabinete do usuário."""
    categoria_id = request.GET.get('categoria')
    usuario_gabinete = request.user.perfil.gabinete

    try:
        quantidade = int(request.GET.get('quantidade', 5))
    except ValueError:
        quantidade = 5

    # ISOLAMENTO DE DADOS: O usuário só
    # consome as perguntas do seu próprio gabinete
    perguntas_query = Pergunta.objects.filter(gabinete=usuario_gabinete)

    if categoria_id:
        perguntas_query = perguntas_query.filter(categoria_id=categoria_id)

    # Aleatoriza a ordem diretamente na query do banco de dados
    perguntas_query = perguntas_query.order_by('?')[:quantidade]

    if not perguntas_query.exists():
        return JsonResponse({'erro': 'Nenhuma pergunta encontrada para o seu gabinete neste critério.'}, status=404)  # noqa: E501

    payload = []
    for pergunta in perguntas_query:
        opcoes = list(pergunta.opcoes.all())
        random.shuffle(opcoes)
        # Baralha a ordem das alternativas na interface do usuário

        payload.append({
            'id': pergunta.id,
            'enunciado': pergunta.enunciado,
            'opcoes': [{'id': o.id, 'texto': o.texto} for o in opcoes]
        })

    return JsonResponse({'perguntas': payload})


@login_required
def processar_resultado_api(request):
    if request.method != 'POST':
        return JsonResponse({'erro': 'Método não permitido.'}, status=405)

    try:
        dados = json.loads(request.body)
        respostas = dados.get('respostas')

        if not respostas:
            return JsonResponse({'erro': 'Nenhuma resposta enviada.'}, status=400)  # noqa: E501

        perfil_usuario = request.user.perfil

        # 1. Cria o histórico principal primeiro
        historico = HistoricoQuiz.objects.create(
            usuario=request.user,
            gabinete=perfil_usuario.gabinete,
            equipe=perfil_usuario.equipe,
            pontuacao=0,  # Atualizaremos após a contagem
            total_perguntas=len(respostas)
        )

        pontuacao = 0
        for p_id, o_id in respostas.items():
            try:
                pergunta = Pergunta.objects.get(id=p_id, gabinete=perfil_usuario.gabinete)  # noqa: E501
                opcao_escolhida = pergunta.opcoes.get(id=o_id)
                opcao_correta = pergunta.opcoes.get(e_correta=True)

                acertou = (opcao_escolhida.id == opcao_correta.id)
                if acertou:
                    pontuacao += 1

                # 2. Salva o rastro individual de cada questão
                RespostaRespondida.objects.create(
                    historico=historico,
                    pergunta=pergunta,
                    opcao_escolhida=opcao_escolhida,
                    acertou=acertou
                )
            except (Pergunta.DoesNotExist, Opcao.DoesNotExist):
                continue

        # 3. Atualiza a pontuação final do histórico
        historico.pontuacao = pontuacao
        historico.save()

        return JsonResponse({'sucesso': True, 'pontuacao': pontuacao, 'total_perguntas': historico.total_perguntas})  # noqa: E501

    except Exception as e:
        return JsonResponse({'erro': str(e)}, status=500)


@login_required
@user_passes_test(e_organizador)
def criar_pergunta(request):
    """Permite ao organizador criar perguntas vinculadas
    estritamente ao seu gabinete."""
    categorias = Categoria.objects.all()

    if request.method == 'POST':
        enunciado = request.POST.get('enunciado')
        categoria_id = request.POST.get('categoria')

        # Captura as opções enviadas pelo formulário dinâmico
        opcoes_texto = request.POST.getlist('opcao_texto')
        opcao_correta_indice = request.POST.get('opcao_correta')
        # Retorna o índice do radio button

        if enunciado and categoria_id and len(opcoes_texto) >= 2:
            # Cria a pergunta amarrando ao gabinete do organizador logado
            pergunta = Pergunta.objects.create(
                gabinete=request.user.perfil.gabinete,
                categoria_id=categoria_id,
                enunciado=enunciado,
                criado_por=request.user
            )

            # Cria as alternativas correspondentes
            for indice, texto_opcao in enumerate(opcoes_texto):
                if texto_opcao.strip():  # Evita salvar opções em branco
                    Opcao.objects.create(
                        pergunta=pergunta,
                        texto=texto_opcao,
                        e_correta=(str(indice) == opcao_correta_indice)
                    )

            return redirect('core:home')

    return render(request, 'core/criar_pergunta.html', {'categorias': categorias})  # noqa: E501


@login_required
@user_passes_test(e_organizador)
def criar_categoria(request):
    """Permite ao organizador criar uma categoria vinculada ao seu gabinete."""
    if request.method == 'POST':
        nome = request.POST.get('nome')
        descricao = request.POST.get('descricao')
        meu_gabinete = request.user.perfil.gabinete

        if nome:
            # Verifica se já existe uma categoria
            # com esse nome no mesmo gabinete
            if Categoria.objects.filter(gabinete=meu_gabinete, nome__iexact=nome).exists():  # noqa: E501
                return render(request, 'core/criar_categoria.html', {
                    'erro': 'Já existe uma categoria com este nome no seu gabinete.',  # noqa: E501
                    'nome': nome, 'descricao': descricao
                })

            Categoria.objects.create(
                nome=nome,
                descricao=descricao,
                gabinete=meu_gabinete
            )
            return redirect('core:criar_pergunta')
        # Redireciona de volta para a tela de perguntas

    return render(request, 'core/criar_categoria.html')


@login_required
@user_passes_test(e_organizador)
def relatorios_gabinete(request):
    """Central de Inteligência e Estatísticas do Gabinete."""
    meu_gabinete = request.user.perfil.gabinete
    equipes = Equipe.objects.filter(gabinete=meu_gabinete)

    # Base de históricos filtrada pelo Gabinete
    historicos = HistoricoQuiz.objects.filter(gabinete=meu_gabinete).select_related('usuario', 'equipe')  # noqa: E501

    # 1. Filtro por Pessoa (Username ou Nome)
    busca_pessoa = request.GET.get('pessoa')
    if busca_pessoa:
        historicos = historicos.filter(
            models.Q(usuario__username__icontains=busca_pessoa) |
            models.Q(usuario__first_name__icontains=busca_pessoa) |
            models.Q(usuario__last_name__icontains=busca_pessoa)
        )

    # 2. Filtro por Equipe
    busca_equipe = request.GET.get('equipe')
    if busca_equipe:
        historicos = historicos.filter(equipe_id=busca_equipe)

    # 3. Filtro por Período (Dia, Semana, Mês)
    periodo = request.GET.get('periodo')
    hoje = timezone.now()
    if periodo == 'dia':
        historicos = historicos.filter(data_envio__date=hoje.date())
    elif periodo == 'semana':
        semana_atras = hoje - timedelta(days=7)
        historicos = historicos.filter(data_envio__gte=semana_atras)
    elif periodo == 'mes':
        mes_atras = hoje - timedelta(days=30)
        historicos = historicos.filter(data_envio__gte=mes_atras)

    historicos = historicos.order_by('-data_envio')

    # Métricas Gerais do Gabinete com base no filtro atual
    total_tentativas = historicos.count()
    total_acertos = sum(h.pontuacao for h in historicos)
    total_respondidas = sum(h.total_perguntas for h in historicos)

    aproveitamento_geral = 0
    if total_respondidas > 0:
        aproveitamento_geral = (total_acertos / total_respondidas) * 100

    context = {
        'historicos': historicos,
        'equipes': equipes,
        'total_tentativas': total_tentativas,
        'aproveitamento_geral': aproveitamento_geral,
        'filtros': {
            'pessoa': busca_pessoa or '',
            'equipe': busca_equipe or '',
            'periodo': periodo or ''
        }
    }
    return render(request, 'core/relatorios.html', context)


@login_required
@user_passes_test(e_organizador)
def detalhes_tentativa(request, historico_id):
    """Exibe o espelho completo de questões, acertos
    e erros de uma tentativa específica."""
    meu_gabinete = request.user.perfil.gabinete

    # Busca a tentativa garantindo o isolamento por gabinete
    historico = get_object_or_404(HistoricoQuiz, id=historico_id, gabinete=meu_gabinete)  # noqa: E501

    # Carrega todas as respostas dadas naquela rodada
    respostas = historico.respostas_detalhadas.select_related('pergunta', 'opcao_escolhida').all()  # noqa: E501

    return render(request, 'core/detalhes_relatorio.html', {
        'historico': historico,
        'respostas': respostas
    })


@login_required
@user_passes_test(e_organizador)
def criar_equipe(request):
    """Permite ao organizador cadastrar
    novas equipes dentro do seu gabinete."""
    meu_gabinete = request.user.perfil.gabinete

    if request.method == 'POST':
        nome = request.POST.get('nome')

        if nome:
            nome = nome.strip()
            # Validação: Evita equipes com o mesmo nome no mesmo gabinete
            if Equipe.objects.filter(gabinete=meu_gabinete, nome__iexact=nome).exists():  # noqa: E501
                return render(request, 'core/criar_equipe.html', {
                    'erro': f'Já existe uma equipe chamada "{nome}" no seu gabinete.',  # noqa: E501
                    'nome': nome
                })

            Equipe.objects.create(
                nome=nome,
                gabinete=meu_gabinete
            )
            return redirect('core:gestao_gabinete')
        # Redireciona para a tela de gestão de pessoal

    return render(request, 'core/criar_equipe.html')


# --- SEÇÃO: GERENCIAR EQUIPES (EDITAR / EXCLUIR) ---

@login_required
@user_passes_test(e_organizador)
def editar_equipe(request, equipe_id):
    meu_gabinete = request.user.perfil.gabinete
    equipe = get_object_or_404(Equipe, id=equipe_id, gabinete=meu_gabinete)

    if request.method == 'POST':
        nome = request.POST.get('nome')
        if nome and nome.strip():
            equipe.nome = nome.strip()
            equipe.save()
            return redirect('core:gestao_gabinete')

    return render(request, 'core/editar_equipe.html', {'equipe': equipe})


@login_required
@user_passes_test(e_organizador)
def excluir_equipe(request, equipe_id):
    meu_gabinete = request.user.perfil.gabinete
    equipe = get_object_or_404(Equipe, id=equipe_id, gabinete=meu_gabinete)
    # Obs: Usuários vinculados a ela terão o campo
    # equipe setado como NULL (comportamento do SET_NULL)
    equipe.delete()
    return redirect('core:gestao_gabinete')


# --- SEÇÃO: ALOCAÇÃO DE PESSOAS (ALTERAR / REMOVER DA EQUIPE) ---

@login_required
@user_passes_test(e_organizador)
def gerenciar_equipe_usuario(request, usuario_id):
    """Permite ao organizador mudar a equipe de um
    servidor ou removê-lo (deixar sem equipe)."""
    meu_gabinete = request.user.perfil.gabinete
    usuario_alvo = get_object_or_404(User, id=usuario_id, perfil__gabinete=meu_gabinete)  # noqa: E501
    equipes = Equipe.objects.filter(gabinete=meu_gabinete)

    if request.method == 'POST':
        equipe_id = request.POST.get('equipe')
        perfil = usuario_alvo.perfil

        if equipe_id == "remover":
            perfil.equipe = None
        elif equipe_id:
            perfil.equipe_id = equipe_id

        perfil.save()
        return redirect('core:gestao_gabinete')

    return render(request, 'core/alterar_equipe_usuario.html', {'usuario_alvo': usuario_alvo, 'equipes': equipes})  # noqa: E501


# --- SEÇÃO: GERENCIAR CATEGORIAS (EDITAR / EXCLUIR) ---

@login_required
@user_passes_test(e_organizador)
def lista_categorias_gabinete(request):
    """Uma pequena tela para listar as categorias específicas
    que o gabinete pode gerenciar."""
    meu_gabinete = request.user.perfil.gabinete
    categorias = Categoria.objects.filter(gabinete=meu_gabinete)
    return render(request, 'core/lista_categorias.html', {'categorias': categorias})  # noqa: E501


@login_required
@user_passes_test(e_organizador)
def editar_categoria(request, categoria_id):
    meu_gabinete = request.user.perfil.gabinete
    categoria = get_object_or_404(Categoria, id=categoria_id, gabinete=meu_gabinete)  # noqa: E501

    if request.method == 'POST':
        nome = request.POST.get('nome')
        descricao = request.POST.get('descricao')
        if nome and nome.strip():
            categoria.nome = nome.strip()
            categoria.descricao = descricao
            categoria.save()
            return redirect('core:lista_categorias_gabinete')

    return render(request, 'core/editar_categoria.html', {'categoria': categoria})  # noqa: E501


@login_required
@user_passes_test(e_organizador)
def excluir_categoria(request, categoria_id):
    meu_gabinete = request.user.perfil.gabinete
    categoria = get_object_or_404(Categoria, id=categoria_id, gabinete=meu_gabinete)  # noqa: E501
    categoria.delete()
    return redirect('core:lista_categorias_gabinete')
