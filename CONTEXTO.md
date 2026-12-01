# Editor PES 2021 — contexto para começar o projeto

Editor próprio para o save do PES 2021 do Marcos (patch "PES 2009 Remake", via sider).
Tudo aqui foi descoberto e testado em 2026-09-28. Os scripts de referência estão em `referencia/scripts`
(eram de uma sessão temporária; os caminhos dentro deles apontam para a pasta antiga `fc/` e `cur.dat` — ajustar).

## Objetivo
- Buscar jogador (nome/ID), listar por time.
- Editar atributos com o **overall do jogo estimado ao vivo**.
- **Ajuste por observação** (principal): usuário digita o overall que VIU no jogo e o alvo; o editor
  sobe/desce os atributos certos (posição + estilo de jogo) e grava. Fórmula nunca é 100% exata; a observação é.
  novo_estimado = visto + conta(novos_atributos) − conta(atributos_atuais).
- Transferências (elencos) atualizando a escalação.
- Opcional: importar elenco/overall de um time do site Fc25_Draft.
- Idioma da interface: português.

## Arquivos
- Save: `%USERPROFILE%\Documents\KONAMI\eFootball PES 2021 SEASON UPDATE\292733975847239682\save\EDIT00000000`
  - Descriptografar: `D:\PES\PES2021 Player Data Editor\Data\Lib\decrypter21.exe EDIT00000000 out` → `out\data.dat`
  - Criptografar: `encrypter21.exe out EDIT_novo`. Ida e volta dá arquivo idêntico. (Não descompilar o editor do autor.)
  - Funções prontas em `D:\PES\EditorPlanilha\pes_planilha.py` (descriptografar, jogadores, ler, escrever, rodar, SAVE).
- Banco do patch: `D:\PES\eFootball PES 2021\PES 2009 Remake\livecpk\PES 2008\Database\common\etc\pesdb\Player.bin`
  (16 bytes de cabeçalho + zlib; regravar = 8 bytes originais + u32 tam. comprimido + u32 tam. descomprimido + zlib).
  Team.bin = 1532 bytes/time, id no +8 (nomes em 158/228/368/718).
- O jogo usa a ficha do save quando existe (e não é "enfeite" com todos atributos iguais); senão, a do banco.

## Save (data.dat)
- Jogadores a partir do offset 124, registros de 312 bytes; id u32 +0; nome UTF-8 +54 (61 bytes).
- Bits relativos ao registro (little-endian no registro inteiro):
  - Atributos 7 bits (valor real): OA 112, BC 119, DRI 320, TIG 128, LP 135, LOF 142, FIN 149, HEA 302, PK 160,
    CUR 167, SPD 174, ACC 181, KP 365, JMP 192, PHY 199, BAL 206, STA 213, DA 288, BW 224, AGG 231.
  - Goleiro: Awareness 238, Catching 245, Reach 256, Clearing 295, Reflexes 358.
  - Altura 80 (8 bits), peso 88 (7), idade 263 (6), posição 269 (4 bits: GK CB LB RB DMF CMF LMF RMF AMF LWF RWF SS CF),
    perna boa 381 (1 = esquerda), estilo de jogo 274 (5 bits, ordem da TELA do jogo), condição 252 (3, +1),
    pé fraco precisão 318 (2, +1), uso 126 (2, +1), habilidades 390 (41 bits), estilos IA 383 (7 bits),
    notas de posição 2 bits GK..AMF 333,335,…,349, LWF 372, RWF 352, SS 354, CF 356.
  - Resistência a lesão: não achada.
- Elencos: blocos de 284 bytes a partir de 0x9d4648 (time u32 + 40 ids u32 + 40 camisas u16 + 40 bytes de marcação;
  marcação 1 = colocado pelo editor), ~736 times, fim 0x3FFFF. Lista sem buracos, até 40.
- Táticas: blocos de 628 bytes a partir de 0xa09880, mesma ordem dos elencos. +484..+523 = ordem da escalação
  (índices de vaga, 255 = vazio). **Ao mudar elenco, atualizar essa ordem** (senão aparece "---").
  +4, +37, +70 = formação EM USO (3 conjuntos de 33 bytes: 11 papéis + 11 pares profundidade/lado, lado maior =
  direita); +164… e +324… são outras formações guardadas, que a partida não usa. Ver `editor/escalacoes.py`.
  Mesma tática: +103..109 instruções sim/não, +144/+146/+147 alcance/linha/densidade, +112+8k avançadas (opção,
  vaga em +4), +524 funções especiais (falta longa, curta 1, curta 2, esc. esq, esc. dir, pênalti, 3 que atacam,
  capitão; 255 = automático), +534 substituições automáticas. Mapa e códigos em `editor/escalacoes.py`.
- Time com poucos jogadores (9) faz o jogo recusar o save inteiro. 12+ funciona.
- Seleções: ids 1–99, 1000–1099, 1550/1551 + inscritas em torneios de seleções (`referencia/selecoes.json`).
  Transferência tira do clube antigo e mantém na seleção.

## Banco (Player.bin, registro 312 bytes)
- id +8, nome +251. Atributos 6 bits (valor−40): OA 370, BC 281, DRI 352, TIG 416, LP 263, LOF 402, FIN 396, HEA 288,
  PK 250, CUR 332, SPD 306, ACC 344, KP 358, JMP 294, PHY 390, BAL 376, STA 338, DA 275, BW 312, AGG 384;
  GK Aw 326, Catch 364, Clearing 269, Reflexes 320, Reach 300.
- Altura 216 (+100), peso 256 (+30), idade 408 (5 bits, +15), posição 434, perna 514, estilo 155, condição 438,
  pé fraco precisão 462, uso 454. Habilidades/estilos IA espalhados: ver
  `C:\Users\Marcola\source\repos\Fc25_Draft\scripts\pes\gerar_base_pes.py` (lista ATRIBUTOS/habilidades).
- Nunca copiar valores do save para o banco.

## Overall
- Não fica gravado: o jogo calcula pelos atributos e pela posição.
- Fórmula linear por grupo (`referencia/formula_pes21.json`, também `D:\PES\EditorPlanilha\formula_overall_pes2021.json`):
  grupos GK, CB, FB(LB/RB), DMF, CMF, WM(LMF/RMF), AMF, WF(LWF/RWF), SS, CF;
  `p` = 25 pesos na ordem OA,BC,DRI,TIG,LP,LOF,FIN,HEA,PK,CUR,SPD,ACC,KP,JMP,PHY,BAL,STA,DA,BW,AGG,
  GK Awareness, GK Catching, GK Clearing, GK Reflexes, GK Reach; `c` = constante. Sem deslocamento extra.
  Ajustada com 424 jogadores do pesdb.net; erro médio ~0,8 contra o jogo.
- O "Rating" do editor Devil Cold52 NÃO é o do jogo. Referência = overall mostrado no jogo.
- Regras de ajuste (ver `referencia/scripts/calibra.py`): subir = atributos do estilo de jogo + maiores pesos da
  posição (goleiro só atributos de GK); descer = desfazer primeiro o que foi subido em relação ao original
  (`referencia/save_original_data.dat`); só rebaixar abaixo do original se o usuário pedir.

## Segurança ao gravar (obrigatório; ver `referencia/scripts/grava.py`)
1. PES2021 e Player Data Editor fechados (o jogo aberto regrava o EDIT com o que tem na memória).
2. O save não pode ter mudado desde a leitura.
3. Backup com data/hora em `D:\PES\EditorPlanilha\backups` (EDIT e Player.bin).
4. Criptografar, descriptografar de novo e comparar antes de substituir.
5. Mudança de atributos só na área de jogadores (< 0x9d4648).

## Site Fc25_Draft
`C:\Users\Marcola\source\repos\Fc25_Draft` (.NET 8/Blazor/Postgres no Docker). Jogadores têm PesId.
`referencia/site_rosters.tsv` = (id site, nome, overall, posição, id PES, time) dos 18 times da Série A.
O overall do site é o alvo; NÃO serve para ajustar a fórmula. O Marcos faz os commits.
