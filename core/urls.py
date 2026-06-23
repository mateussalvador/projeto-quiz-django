from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

app_name = 'core'

urlpatterns = [
    # --- TELAS PRINCIPAIS (HTML) ---
    path('', views.home_quiz, name='home'),
    path('quiz/', views.tela_jogar_quiz, name='jogar'),

    # --- AUTENTICAÇÃO E PERFIL ---
    path('cadastro/', views.cadastrar_usuario, name='cadastro'),
    path('login/', auth_views.LoginView.as_view(template_name='core/login.html'), name='login'),  # noqa: E501
    path('logout/', auth_views.LogoutView.as_view(next_page='core:login'), name='logout'),  # noqa: E501

    # --- ENDPOINTS DA API (JSON) ---
    path('api/equipes/', views.carregar_equipes_api, name='api_equipes'),
    path('api/perguntas/', views.obter_perguntas_api, name='api_perguntas'),
    path('api/responder/', views.processar_resultado_api, name='api_responder'),  # noqa: E501
    path('gabinete/gestao/', views.gestao_gabinete, name='gestao_gabinete'),
    path('gabinete/alternar-status/<int:usuario_id>/', views.alternar_organizador, name='alternar_organizador'),  # noqa: E501
    path('pergunta/nova/', views.criar_pergunta, name='criar_pergunta'),
    path('categoria/nova/', views.criar_categoria, name='criar_categoria'),
    path('gabinete/relatorios/', views.relatorios_gabinete, name='relatorios_gabinete'),  # noqa: E501
    path('gabinete/relatorios/detalhes/<int:historico_id>/', views.detalhes_tentativa, name='detalhes_tentativa'),  # noqa: E501
    path('gabinete/equipe/nova/', views.criar_equipe, name='criar_equipe'),
    # --- GERENCIAMENTO DE EQUIPES E INTEGRANTES ---
    path('gabinete/equipe/editar/<int:equipe_id>/', views.editar_equipe, name='editar_equipe'),  # noqa: E501
    path('gabinete/equipe/excluir/<int:equipe_id>/', views.excluir_equipe, name='excluir_equipe'),  # noqa: E501
    path('gabinete/usuario/equipe/<int:usuario_id>/', views.gerenciar_equipe_usuario, name='gerenciar_equipe_usuario'),  # noqa: E501

    # --- GERENCIAMENTO DE CATEGORIAS ---
    path('gabinete/categorias/', views.lista_categorias_gabinete, name='lista_categorias_gabinete'),  # noqa: E501
    path('gabinete/categoria/editar/<int:categoria_id>/', views.editar_categoria, name='editar_categoria'),  # noqa: E501
    path('gabinete/categoria/excluir/<int:categoria_id>/', views.excluir_categoria, name='excluir_categoria'),  # noqa: E501
]
