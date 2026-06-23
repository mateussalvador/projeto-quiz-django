from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import User
from .models import Categoria, Pergunta, Opcao, HistoricoQuiz, Gabinete, Equipe, Perfil  # noqa: E501

# --- CONFIGURAÇÃO DE PERFIL (EXIBIÇÃO INLINE NO USUÁRIO NATIVO) ---


class PerfilInline(admin.StackedInline):
    model = Perfil
    can_delete = False
    verbose_name_plural = 'Vínculo Corporativo (Tribunal)'


# Desregistra o Admin nativo do User para registrar
# o nosso customizado com o Inline do Perfil
admin.site.unregister(User)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    inlines = (PerfilInline,)
    list_display = ('username', 'email', 'first_name', 'last_name', 'is_staff', 'get_gabinete', 'get_equipe')  # noqa: E501
    list_filter = ('is_staff', 'is_superuser', 'perfil__gabinete')

    def get_gabinete(self, obj):
        return obj.perfil.gabinete.nome if obj.perfil.gabinete else "-"
    get_gabinete.short_description = 'Gabinete'

    def get_equipe(self, obj):
        return obj.perfil.equipe.nome if obj.perfil.equipe else "-"
    get_equipe.short_description = 'Equipe'

    def save_related(self, request, form, formsets, change):
        """
        Garante que o formulário Inline do Admin use o perfil já criado
        pelo Signal post_save, evitando o erro de UNIQUE constraint.
        """
        # Se for um usuário novo sendo criado
        if not change:
            user = form.instance
            for formset in formsets:
                if formset.model == Perfil:
                    # Associa o formulário ao perfil que o
                    # Signal acabou de criar no banco
                    formset.instance = user
                    # Força os formulários internos a entenderem que o
                    # objeto já existe (evita o INSERT)
                    for inline_form in formset.forms:
                        inline_form.instance = user.perfil

        # Executa o salvamento padrão dos
        # relacionamentos com as instâncias corrigidas
        super().save_related(request, form, formsets, change)


# --- ESTRUTURA CORPORATIVA (GERENCIAMENTO EXCLUSIVO DA TI / SUPERUSUÁRIOS) ---

@admin.register(Gabinete)
class GabineteAdmin(admin.ModelAdmin):
    list_display = ('nome',)
    search_fields = ('nome',)

    # Apenas Superusuários do Tribunal gerenciam a existência de Gabinetes
    def has_module_permission(self, request): return request.user.is_superuser
    def has_add_permission(self, request): return request.user.is_superuser
    def has_change_permission(self, request, obj=None): return request.user.is_superuser  # noqa: E501
    def has_delete_permission(self, request, obj=None): return request.user.is_superuser  # noqa: E501


@admin.register(Equipe)
class EquipeAdmin(admin.ModelAdmin):
    list_display = ('nome', 'gabinete')
    list_filter = ('gabinete',)
    search_fields = ('nome',)

    # Apenas Superusuários do Tribunal gerenciam
    # as estruturas das equipes no Admin global
    def has_module_permission(self, request): return request.user.is_superuser
    def has_add_permission(self, request): return request.user.is_superuser
    def has_change_permission(self, request, obj=None): return request.user.is_superuser  # noqa: E501
    def has_delete_permission(self, request, obj=None): return request.user.is_superuser  # noqa: E501


# --- GERENCIAMENTO DE QUIZ E PERGUNTAS (AUDITORIA GLOBAL) ---

class OpcaoInline(admin.TabularInline):
    model = Opcao
    extra = 4       # Exibe 4 campos vazios por padrão
    min_num = 2     # Exige no mínimo 2 alternativas
    max_num = 10


@admin.register(Pergunta)
class PerguntaAdmin(admin.ModelAdmin):
    inlines = [OpcaoInline]
    list_display = ('enunciado_curto', 'gabinete', 'categoria', 'criado_por', 'criado_em')  # noqa: E501
    list_filter = ('gabinete', 'categoria', 'criado_por')
    search_fields = ('enunciado',)
    readonly_fields = ('criado_por',)

    def enunciado_curto(self, obj):
        return f"{obj.enunciado[:60]}..." if len(obj.enunciado) > 60 else obj.enunciado  # noqa: E501
    enunciado_curto.short_description = 'Enunciado da Pergunta'

    def save_model(self, request, obj, form, change):
        # Assina automaticamente o criador da
        # pergunta ao salvar pelo painel admin (se for o caso)
        if not change:
            obj.criado_por = request.user
        super().save_model(request, obj, form, change)


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ('nome', 'descricao')
    search_fields = ('nome',)


@admin.register(HistoricoQuiz)
class HistoricoQuizAdmin(admin.ModelAdmin):
    list_display = ('usuario', 'get_gabinete_envio', 'get_equipe_envio', 'pontuacao', 'total_perguntas', 'aproveitamento', 'data_envio')  # noqa: E501
    list_filter = ('data_envio', 'gabinete', 'usuario')
    readonly_fields = ('usuario', 'gabinete', 'equipe', 'pontuacao', 'total_perguntas', 'data_envio')  # noqa: E501
    search_fields = ('usuario__username',)

    def get_gabinete_envio(self, obj):
        return obj.gabinete.nome if obj.gabinete else "Sem registro"
    get_gabinete_envio.short_description = 'Gabinete no Envio'

    def get_equipe_envio(self, obj):
        return obj.equipe.nome if obj.equipe else "Sem registro"
    get_equipe_envio.short_description = 'Equipe no Envio'

    def aproveitamento(self, obj):
        if obj.total_perguntas > 0:
            return f"{((obj.pontuacao / obj.total_perguntas) * 100):.1f}%"
        return "0.0%"
    aproveitamento.short_description = '% de Acertos'

    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False
