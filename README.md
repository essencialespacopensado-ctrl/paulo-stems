# PAULO STEMS

Painel do REAPER (Windows) para separar e tratar áudio com IA.

## Versão 4.0: botão 03 SEPARAR NAIPES

- Uma trilha para cada cantor: soprano, contralto, tenor, barítono e baixo.
- Separa vozes parecidas cantando a mesma letra, dividindo pela nota de cada uma.
- Reconhece o timbre, para as trilhas não trocarem de cantor.
- Regiões com o nome da voz (ex.: SOPRANO) em cima de um solo viram referência.
- A soma das trilhas é igual ao áudio original.

## Como atualizar

Este pacote atualiza um PAULO STEMS **já instalado**. Ele não instala do zero.

1. Baixe o arquivo `PAULO_STEMS_atualizacao.zip` e extraia.
2. Dê dois cliques em `ATUALIZAR_PAULO_STEMS.bat`.

O atualizador guarda uma cópia dos arquivos atuais e não mexe nos outros botões.
No primeiro uso, pode baixar até 1,5 GB de modelos de IA, no disco D:.

## Créditos

- `timbre.pt`: pesos do [Resemblyzer](https://github.com/resemble-ai/Resemblyzer) (licença Apache 2.0), reduzidos para meia precisão.
- Separação: [python-audio-separator](https://github.com/nomadkaraoke/python-audio-separator).
