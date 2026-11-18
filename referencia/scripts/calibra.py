# Ajusta jogadores pelo overall REAL visto no jogo:  observado -> alvo do site.
# Subir: atributos do estilo/posição.  Descer: só desfaz subidas minhas (compara com o save/banco originais).
import sys, json, zlib, struct, tempfile, shutil, os, numpy as np
sys.path.insert(0, r'D:/PES/EditorPlanilha'); sys.path.insert(0,'fc'); import pes_planilha as p
from gerar_consts import ATRIBUTOS
APLICAR = len(sys.argv) > 2 and sys.argv[2] == 'aplicar'
OBS=json.load(open(sys.argv[1],encoding='utf8'))       # {"nome": [pes_id, visto_no_jogo, alvo_site]}
F=json.load(open('fc/formula_pes21.json')); GRP=['GK','CB','FB','FB','DMF','CMF','WM','WM','AMF','WF','WF','SS','CF']
N=['OA','BC','DRI','TIG','LP','LOF','FIN','HEA','PK','CUR','SPD','ACC','KP','JMP','PHY','BAL','STA','DA','BW','AGG','GKA','GKC','GKCL','GKR','GKRE']
I={n:i for i,n in enumerate(N)}
ESTILO={1:['OA','FIN','ACC','SPD'],2:['OA','ACC','SPD','BC'],3:['FIN','OA','HEA','PHY'],4:['HEA','PHY','JMP','BC'],5:['DRI','LP','BC','TIG'],6:['SPD','ACC','DRI','FIN'],7:['SPD','DRI','ACC','TIG'],8:['LOF','CUR','SPD','STA'],9:['BC','DRI','LP','TIG'],10:['OA','FIN','BC','DRI'],11:['STA','BW','LP','DA'],12:['DA','BW','PHY','HEA'],13:['BW','AGG','DA','STA'],14:['LP','LOF','BC','TIG'],15:['SPD','STA','LOF','ACC'],16:['DA','BW','STA','SPD'],17:['SPD','STA','FIN','OA'],18:['DA','BW','HEA','OA'],19:['LP','LOF','DA','BC'],20:['GKA','GKR','GKRE','GKC'],21:['GKA','GKR','GKRE','GKC']}
DBP=r'D:/PES/eFootball PES 2021/PES 2009 Remake/livecpk/PES 2008/Database/common/etc/pesdb/Player.bin'
d=bytearray(open('cur.dat','rb').read()); pl=bytearray(zlib.decompress(open(DBP,'rb').read()[16:]))
d0=open('cmp/a/out/data.dat','rb').read()                                        # save original
pl0=zlib.decompress(open(r'D:/PES/EditorPlanilha/backups/Player.bin_2026-09-28_01-19-23','rb').read()[16:])  # banco original
E={pid:o for _,o,pid,_ in p.jogadores(d)}; E0={pid:o for _,o,pid,_ in p.jogadores(d0)}
D={struct.unpack_from('<I',pl,k*312+8)[0]:k*312 for k in range(len(pl)//312)}
def bits(buf,o,b,w): return (int.from_bytes(buf[o:o+312],'little')>>b)&((1<<w)-1)
def esc(buf,o,b,w,val):
    v=int.from_bytes(buf[o:o+312],'little'); m=((1<<w)-1)<<b; buf[o:o+312]=((v&~m)|((val<<b)&m)).to_bytes(312,'little')
def conta(a,pos): f=F[GRP[pos]]; return sum(w*x for w,x in zip(f['p'],a))+f['c']
rel=[]
for nome,(pid,visto,alvo) in OBS.items():
    save=pid in E and len({bits(d,E[pid],s,7) for _,s in ATRIBUTOS[:20]})>3
    if save:
        a=[bits(d,E[pid],s,7) for _,s in ATRIBUTOS]; pos=bits(d,E[pid],269,4); est=bits(d,E[pid],274,5)
        orig=[bits(d0,E0[pid],s,7) for _,s in ATRIBUTOS] if pid in E0 else a
    else:
        a=[bits(pl,D[pid],b,6)+40 for b,_ in ATRIBUTOS]; pos=bits(pl,D[pid],434,4); est=bits(pl,D[pid],155,5)
        orig=[bits(pl0,D[pid],b,6)+40 for b,_ in ATRIBUTOS]
    base=conta(a,pos); real=lambda x: visto+conta(x,pos)-base          # calibrado no valor visto
    w=np.array(F[GRP[pos]]['p']); perm=set(range(20,25)) if pos==0 else set(range(20))
    prio=[i for i in dict.fromkeys([I[x] for x in ESTILO.get(est,[])]+[int(i) for i in np.argsort(-w) if w[i]>0.05]) if i in perm]
    novo=a[:]
    if alvo>visto:
        while real(novo)<alvo-0.3:
            mov=False
            for i in prio:
                if novo[i]<99 and real(novo)<alvo-0.3: novo[i]+=1; mov=True
            if not mov: break
    elif alvo<visto:
        subidos=sorted([i for i in range(25) if novo[i]>orig[i]], key=lambda i:-w[i])   # desfaz o que eu subi
        while real(novo)>alvo+0.3:
            mov=False
            for i in subidos:
                if novo[i]>orig[i] and real(novo)>alvo+0.3: novo[i]-=1; mov=True
            if not mov: break
    if save:
        for i,(_,s) in enumerate(ATRIBUTOS): esc(d,E[pid],s,7,novo[i])
    else:
        for i,(b,_) in enumerate(ATRIBUTOS): esc(pl,D[pid],b,6,novo[i]-40)
    rel.append(f"{nome:18} ficha {'save' if save else 'banco'} | jogo {visto} -> ~{real(novo):.0f} (site {alvo}) | "+str({N[i]:novo[i]-a[i] for i in range(25) if novo[i]!=a[i]}))
print('\n'.join(rel))
if APLICAR: open('fc/novo_data.dat','wb').write(d); open('fc/novo_player.dec','wb').write(pl); print('pronto pra gravar')
