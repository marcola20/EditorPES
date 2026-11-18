# Editor PES 2021

Editor do save do PES 2021 (patch "PES 2009 Remake"): busca jogadores, edita atributos com o overall estimado
ao vivo, ajusta pelo overall visto no jogo e sincroniza os elencos com o site Fc25_Draft.
Detalhes técnicos do formato do save e do banco estão em [CONTEXTO.md](CONTEXTO.md).

## Abrir o editor

Precisa de Python 3.10 ou mais novo (só biblioteca padrão, nada para instalar).

- Dê dois cliques em **`Abrir Editor PES.bat`**; ou
- dê dois cliques em **`EditorPES.pyw`** (abre com `pythonw`, sem janela de console); ou
- pelo terminal, na pasta do projeto: `python EditorPES.pyw` (mostra erros no console).

Os caminhos do save, do `Player.bin` do patch, do `decrypter21.exe`/`encrypter21.exe` e da pasta de backups
estão em [`editor/config.py`](editor/config.py). Ajuste lá se algo mudar de lugar.

## Importar elencos do Fc25_Draft

O editor lê os times do site (`https://cbfv-app.onrender.com`) e deixa os elencos do jogo iguais a eles.

1. **Ligações com o site…** — confira qual jogador do PES corresponde a cada jogador do site
   ("Baixar do site de novo" atualiza a lista). Só jogadores com ligação confirmada entram nas transferências.
2. **Conferir transferências…** — o editor baixa os times do site e mostra o que muda: trocas entre times do site,
   chegadas de fora e dispensas (vão para um time da Série B do jogo; clique em "Vai para" para escolher outro).
   Desmarque o que não quiser aplicar.
3. **Gravar alterações** — grava as transferências no save, atualizando camisa e escalação.

Para o overall: escolha o time, clique em **Conferir time no jogo…**, digite o overall que aparece no jogo e use
**Calcular ajustes**; o alvo é o overall do site. **Ajustar todos pelo site…** faz o mesmo para todos os ligados.

Leitura do site não precisa de login. Enviar dados ao site precisa de `dados/site.json` com `{"url": "...", "token": "..."}`
(fora do git — nunca coloque o token no código).

## Antes de gravar

- Feche o PES 2021 e o Player Data Editor (o jogo aberto regrava o save com o que tem na memória).
- O editor faz backup com data e hora em `D:\PES\EditorPlanilha\backups` e confere o save criptografado antes de
  substituir.

## Testes

```
python testes\teste_editor.py
```

Lê o save e o banco reais, mas só grava em cópias temporárias.
