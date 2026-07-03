from django.db import models
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver

# --- MODELOS DE ESTRUTURA CORPORATIVA (TRIBUNAL) ---


class Gabinete(models.Model):
    nome = models.CharField(max_length=150, unique=True, verbose_name="Nome do Gabinete")  # noqa: E501

    class Meta:
        verbose_name = "Gabinete"
        verbose_name_plural = "Gabinetes"

    def __str__(self):
        return self.nome


class Equipe(models.Model):
    gabinete = models.ForeignKey(
        Gabinete,
        on_delete=models.CASCADE,
        related_name='equipes',
        verbose_name="Gabinete"
    )
    nome = models.CharField(max_length=150, verbose_name="Nome da Equipe")

    class Meta:
        verbose_name = "Equipe"
        verbose_name_plural = "Equipes"
        unique_together = ('gabinete', 'nome')
        # Evita equipes com nomes duplicados no mesmo gabinete

    def __str__(self):
        return f"{self.nome} ({self.gabinete.nome})"


class Perfil(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='perfil')  # noqa: E501
    gabinete = models.ForeignKey(
        Gabinete,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="Gabinete"
    )
    equipe = models.ForeignKey(
        Equipe,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="Equipe"
    )

    class Meta:
        verbose_name = "Perfil do Usuário"
        verbose_name_plural = "Perfis dos Usuários"

    def __str__(self):
        return f"Perfil de {self.user.username}"


# --- SIGNALS PARA O PERFIL ---
# Criam e salvam o Perfil automaticamente sempre que um User for manipulado

@receiver(post_save, sender=User)
def criar_perfil_usuario(sender, instance, created, **kwargs):
    if created:
        Perfil.objects.get_or_create(user=instance)


@receiver(post_save, sender=User)
def salvar_perfil_usuario(sender, instance, **kwargs):
    instance.perfil.save()


# --- MODELOS DO QUIZ (ISOLADOS POR GABINETE) ---

class Categoria(models.Model):
    nome = models.CharField(max_length=100, verbose_name="Nome da Categoria")
    descricao = models.TextField(blank=True, null=True, verbose_name="Descrição")  # noqa: E501
    gabinete = models.ForeignKey(
        Gabinete,
        on_delete=models.CASCADE,
        related_name='categorias',
        verbose_name="Gabinete Proprietário",
        null=True,  # Null permite categorias globais criadas pela TI
        blank=True,
    )

    class Meta:
        verbose_name = "Categoria"
        verbose_name_plural = "Categorias"
        # Garante que não existam duas categorias com o mesmo
        # nome dentro do mesmo gabinete
        unique_together = ('gabinete', 'nome')

    def __str__(self):
        if self.gabinete:
            return f"[{self.gabinete.nome}] {self.nome}"
        return f"[Global] {self.nome}"


class Pergunta(models.Model):
    gabinete = models.ForeignKey(
        Gabinete,
        on_delete=models.CASCADE,
        related_name='perguntas',
        verbose_name="Gabinete Proprietário"
    )
    categoria = models.ForeignKey(
        Categoria,
        on_delete=models.CASCADE,
        related_name='perguntas',
        verbose_name="Categoria"
    )
    enunciado = models.TextField(verbose_name="Enunciado da Pergunta")
    criado_em = models.DateTimeField(auto_now_add=True, verbose_name="Criado em")  # noqa: E501
    criado_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        limit_choices_to={'is_staff': True},
        verbose_name="Organizador"
    )

    class Meta:
        verbose_name = "Pergunta"
        verbose_name_plural = "Perguntas"

    def __str__(self):
        return f"[{self.gabinete.nome}] {self.enunciado[:50]}..."


class Opcao(models.Model):
    pergunta = models.ForeignKey(
        Pergunta,
        on_delete=models.CASCADE,
        related_name='opcoes',
        verbose_name="Pergunta"
    )
    texto = models.CharField(max_length=255, verbose_name="Texto da Opção")
    e_correta = models.BooleanField(default=False, verbose_name="É a resposta correta?")  # noqa: E501

    class Meta:
        verbose_name = "Opção"
        verbose_name_plural = "Opções"

    def __str__(self):
        return self.texto


class HistoricoQuiz(models.Model):
    usuario = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='historicos',
        verbose_name="Usuário"
    )
    gabinete = models.ForeignKey(
        Gabinete,
        on_delete=models.SET_NULL,
        null=True,
        verbose_name="Gabinete no envio"
    )
    equipe = models.ForeignKey(
        Equipe,
        on_delete=models.SET_NULL,
        null=True,
        verbose_name="Equipe no envio"
    )
    pontuacao = models.IntegerField(verbose_name="Pontuação (Acertos)")
    total_perguntas = models.IntegerField(verbose_name="Total de Perguntas")
    data_envio = models.DateTimeField(auto_now_add=True, verbose_name="Realizado em")  # noqa: E501

    class Meta:
        verbose_name = "Histórico de Quiz"
        verbose_name_plural = "Históricos de Quizzes"

    def __str__(self):
        gabinete_nome = self.gabinete.nome if self.gabinete else "Sem Gabinete"
        return f"{self.usuario.username} ({gabinete_nome}) - {self.pontuacao}/{self.total_perguntas}"  # noqa: E501


class RespostaRespondida(models.Model):
    historico = models.ForeignKey(HistoricoQuiz, on_delete=models.CASCADE, related_name='respostas_detalhadas')  # noqa: E501
    pergunta = models.ForeignKey(Pergunta, on_delete=models.CASCADE, related_name='respostas_recebidas')  # noqa: E501
    opcao_escolhida = models.ForeignKey(Opcao, on_delete=models.CASCADE, related_name='escolhas_usuarios')  # noqa: E501
    acertou = models.BooleanField()
    tempo_gasto = models.FloatField(default=0.0, verbose_name="Tempo gasto (em segundos)")  # noqa: E501

    class Meta:
        verbose_name = "Resposta Respondida"
        verbose_name_plural = "Respostas Respondidas"
