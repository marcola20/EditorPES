# Editor PES 2021

Editor do save do PES 2021 (patch "PES 2009 Remake"): busca jogadores, edita atributos com o overall estimado
ao vivo, ajusta pelo overall visto no jogo e sincroniza os elencos com o site Fc25_Draft.
Detalhes técnicos do formato do save e do banco estão em [CONTEXTO.md](CONTEXTO.md).

## Abrir o editor

Precisa de Python 3.10 ou mais novo (só biblioteca padrão, nada para instalar).

- Dê dois cliques em **`Abrir Editor PES.bat`**; ou
- dê dois cliques em **`EditorPES.pyw`** (abre com `pythonw`, sem janela de console); ou
- pelo terminal, na pasta do projeto: `python EditorPES.pyw` (mostra erros no console).

Os caminhos deste PC (pasta do PES, pasta do PES2021 Player Data Editor, save e backups) ficam em
**`caminhos.ini`**, que não vai para o git. Na primeira vez o editor cria ele a partir de
[`caminhos.exemplo.ini`](caminhos.exemplo.ini), acha o save sozinho em `Documentos\KONAMI` (o Documentos de verdade,
mesmo no OneDrive ou em outro disco) e pergunta numa janela o que não achar, gravando no `caminhos.ini`.

## Usar em outro PC

O jeito mais fácil é baixar o **`EditorPES-vX.Y.Z.zip`** na página de
[releases](https://github.com/marcola20/EditorPES/releases). Ele já traz
um Python próprio, com o tkinter: não precisa instalar nada. Descompacte, siga o `LEIA-ME.txt` e abra pelo
**`Abrir Editor PES.bat`**. Versão nova: descompacte o zip novo por cima (o `caminhos.ini`, o `dados/site.json` e os
backups ficam).

Pelo código (sem o zip):

1. **Python 3.10+** (só a biblioteca padrão).
2. **O mesmo PES 2021 com o patch "PES 2009 Remake"** (a pasta do patch, com faces e camisas instaladas).
3. **PES2021 Player Data Editor** — o editor usa o `decrypter21.exe` e o `encrypter21.exe` de `Data\Lib` para abrir e
   gravar o save. É de terceiros: baixe à parte.
4. **`caminhos.ini`** — copie de `caminhos.exemplo.ini` e ajuste as pastas.
5. **`dados/site.json`** — `{"url": "https://cbfv-app.onrender.com", "token": "<token de admin>"}` (não vai para o
   git).
6. **Um save com os mesmos elencos do PC principal** — transferências, evoluções e camisas são gravadas só no save de
   quem cuida disso. Copie o `EDIT00000000` atualizado; senão as escalações avisam "não está no elenco do jogo".

**Modo restrito (padrão em outro PC):** sem `modo = completo` na seção `[editor]` do `caminhos.ini`, o editor mostra
só **Escalações do site**, **Conferir transferências**, **Recarregar** e **Gravar alterações**, sem o painel de editar
jogador. Do site ele só lê, e a única coisa que manda é marcar como **vistas** as escalações que estão no jogo (some
o aviso em /admin/escalacoes); grava no save deste PC. O `aplicar_escalacoes.py`, que o Auto_PES21 chama antes de
abrir o jogo, faz o mesmo. Atributos, evoluções,
camisas, ligações e liga de base ficam no PC principal (`modo = completo`), para dois PCs não mandarem coisas
diferentes ao site.

## Escalações do site

`python aplicar_escalacoes.py` (ou **Escalações do site…**) põe no save a escalação ATIVA de cada time do site:
formação (o papel de cada um vem da posição do site), titulares, banco, funções especiais (capitão, batedores e os 3
que atacam; "Melhor na função" vem escolhido pelo site), instruções ofensivas, defensivas e avançadas e substituições
automáticas. `--simular` só mostra o que mudaria. O PES precisa estar fechado.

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

## Publicar uma versão (release)

```
git tag v1.2.0
git push origin v1.2.0
```

O GitHub roda o `empacotar.py` (código do git + Python embutido + tkinter) e cria a release com o zip
(`.github/workflows/release.yml`). Para testar o pacote aqui: `python empacotar.py 1.2.0` (sai em `dist/`).
