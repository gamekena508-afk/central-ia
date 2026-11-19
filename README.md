# Central IA

Painel local para geração de fala com OmniVoice e ferramentas de áudio com XTTS. As funções incluem referências de voz, fusão, biometria, importação, conversão e download de mídia.

## Iniciar no Windows

Use Python 3.11 ou posterior. Na raiz deste repositório, execute:

```powershell
python app/backend/server.py
```

Abra a [Central IA](http://127.0.0.1:8877/). O painel inicia sem carregar modelos.

- **Gerar fala** usa OmniVoice. Escolha a voz e, se desejar, ajuste velocidade, semente, passos e intensidade da orientação.
- **Ferramentas de voz** reúne as funções do XTTS. A tela oferece **Ligar XTTS** quando o motor está desligado.
- **Configurações** permite indicar executáveis, diretórios de trabalho, portas e modelos instalados no computador.

O repositório contém o painel e o código de integração. A síntese OmniVoice com os perfis da instalação original requer o catálogo e as referências de voz locais. As ferramentas do XTTS requerem uma instalação compatível com as rotas usadas em `app/frontend/assets/xtts-tools.js`. Os motores, pesos, vozes e catálogos são instalados e administrados separadamente, de acordo com suas licenças.

## Dados locais

O servidor da Central escuta em `127.0.0.1`. Dados, credenciais de acesso à API, arquivos de configuração e saídas são criados sob `data/`. Use este painel em um ambiente local confiável.
