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
   chegadas de fora e dispensas (vão para um dos 10 times dos veteranos na Série B do jogo; clique em "Vai para"
   para escolher outro). Desmarque o que não quiser aplicar.
3. **Gravar alterações** — grava as transferências no save, atualizando camisa e escalação.

## Liga de base (Série B do jogo)

**Liga de base…** sorteia os 10 PRIMEIROS times da Série B do jogo (a ordem da tela de seleção) com os sem clube do
site: todos até 23 anos (a idade do draft) e zagueiros/laterais até 25. Cada time ganha uma formação de 4 atrás
(4-4-2, 4-3-3 ou 4-1-2-1-2, conforme os pontas e atacantes que houver), 14 ou 15 jogadores, titular = maior overall
(com troca entre times para deixar as médias dos titulares iguais). Quem estava nesses times sai: sem clube do site
vai para os outros 10 times da Série B (os "veteranos", que também recebem os dispensados) e jogador só do jogo vai
para a Colômbia ou o Chile. Os veteranos ficam com até 36 (sobra vaga para dispensas).

Confira na janela (Sortear de novo troca o sorteio), clique em **Preparar para gravar** e depois **Gravar
alterações** com o PES fechado. A formação é copiada de um time do jogo que já joga nela; o sorteio gravado fica
em `dados/liga_base.json`. A lista de times de cada liga é a do SAVE (blocos de 32 times; Série B em `0xA08ED0`,
Chile `0xA08FD0`, Colômbia `0xA09050`) — o `CompetitionEntry.bin` do patch não é o que o jogo mostra.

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
