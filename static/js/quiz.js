// Função auxiliar para capturar o token CSRF do Cookie do Django
function getCookie(name) {
    let cookieValue = null;
    if (document.cookie && document.cookie !== '') {
        const cookies = document.cookie.split(';');
        for (let i = 0; i < cookies.length; i++) {
            const cookie = cookies[i].trim();
            if (cookie.substring(0, name.length + 1) === (name + '=')) {
                cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                break;
            }
        }
    }
    return cookieValue;
}

document.addEventListener('DOMContentLoaded', () => {
    const configEl = document.getElementById('quiz-config');
    const categoria = configEl.dataset.categoria;
    const quantidade = configEl.dataset.quantidade;

    let perguntas = [];
    let indiceAtual = 0;
    let respostasUsuario = {}; // Formato: {pergunta_id: opcao_id}

    const loadingScreen = document.getElementById('loading-screen');
    const gameScreen = document.getElementById('game-screen');
    const resultScreen = document.getElementById('result-screen');
    
    const questionText = document.getElementById('question-text');
    const optionsContainer = document.getElementById('options-container');
    const progressText = document.getElementById('progress-text');
    const progressFill = document.getElementById('progress-fill');
    const btnNext = document.getElementById('btn-next');

    // Inicializa carregando dados do Back-end
    fetch(`/api/perguntas/?categoria=${categoria}&quantidade=${quantidade}`)
        .then(response => response.json())
        .then(data => {
            if (data.erro) {
                alert(data.erro);
                window.location.href = '/';
                return;
            }
            perguntas = data.perguntas;
            loadingScreen.classList.add('hidden');
            gameScreen.classList.remove('hidden');
            renderizarPergunta();
        });

    function renderizarPergunta() {
        const pergunta = perguntas[indiceAtual];
        
        // Atualiza textos e progresso
        questionText.innerText = pergunta.enunciado;
        progressText.innerText = `Pergunta ${indiceAtual + 1} de ${perguntas.length}`;
        progressFill.style.width = `${((indiceAtual + 1) / perguntas.length) * 100}%`;
        
        // Limpa e renderiza as opções
        optionsContainer.innerHTML = '';
        pergunta.opcoes.forEach(opcao => {
            const button = document.createElement('button');
            button.className = 'option-btn';
            button.innerText = opcao.texto;
            
            // Se já respondeu e voltou/recarregou mantém classe de seleção
            if (respostasUsuario[pergunta.id] == opcao.id) {
                button.classList.add('selected');
            }

            button.addEventListener('click', () => {
                document.querySelectorAll('.option-btn').forEach(btn => btn.classList.remove('selected'));
                button.classList.add('selected');
                
                respostasUsuario[pergunta.id] = opcao.id;
                btnNext.classList.remove('hidden');
                btnNext.removeAttribute('disabled');
            });

            optionsContainer.appendChild(button);
        });

        // Configura texto do botão finalizer/avançar
        if (indiceAtual === perguntas.length - 1) {
            btnNext.innerText = 'Finalizar Quiz';
        } else {
            btnNext.innerText = 'Avançar';
        }
        
        // Esconde o botão avançar até que se selecione uma resposta na nova pergunta
        if (!respostasUsuario[pergunta.id]) {
            btnNext.classList.add('hidden');
            btnNext.setAttribute('disabled', 'true');
        }
    }

    btnNext.addEventListener('click', () => {
        if (indiceAtual < perguntas.length - 1) {
            indiceAtual++;
            renderizarPergunta();
        } else {
            enviarResultados();
        }
    });

    function enviarResultados() {
        gameScreen.classList.add('hidden');
        loadingScreen.innerText = "Calculando pontuação e salvando histórico...";
        loadingScreen.classList.remove('hidden');

        fetch('/api/responder/', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCookie('csrftoken')
            },
            body: JSON.stringify({ respostas: respostasUsuario })
        })
        .then(response => response.json())
        .then(data => {
            loadingScreen.classList.add('hidden');
            resultScreen.classList.remove('hidden');

            document.getElementById('final-score').innerText = data.pontuacao;
            document.getElementById('total-score').innerText = data.total_perguntas;
            
            const pct = (data.pontuacao / data.total_perguntas) * 100;
            document.getElementById('feedback-text').innerText = pct >= 70 ? "Parabéns! Excelente desempenho." : "Bom esforço! Continue praticando.";

            // Renderiza o resumo detalhado
            const detailsContainer = document.getElementById('details-container');
            detailsContainer.innerHTML = '<h3>Resumo das Questões:</h3>';
            
            data.detalhes.forEach(item => {
                const div = document.createElement('div');
                div.className = `detail-item ${item.acertou ? 'correto' : 'errado'}`;
                div.innerHTML = `
                    <p><strong>Questão:</strong> ${item.enunciado}</p>
                    <p><strong>Resultado:</strong> ${item.acertou ? 'Você acertou!' : 'Você errou.'}</p>
                    <p><small>Gabarito: ${item.opcao_correta_texto}</small></p>
                `;
                detailsContainer.appendChild(div);
            });
        });
    }
});