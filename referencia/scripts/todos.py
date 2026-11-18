# Monta a lista de todos os jogadores do site com o overall do jogo estimado pela fórmula nova.
import sys, json, zlib, struct; sys.path.insert(0, r'D:/PES/EditorPlanilha'); sys.path.insert(0,'fc'); import pes_planilha as p
from gerar_consts import ATRIBUTOS
F=json.load(open('fc/formula_pes21.json')); GRP=['GK','CB','FB','FB','DMF','CMF','WM','WM','AMF','WF','WF','SS','CF']
DBP=r'D:/PES/eFootball PES 2021/PES 2009 Remake/livecpk/PES 2008/Database/common/etc/pesdb/Player.bin'
d=open('cur.dat','rb').read(); pl=zlib.decompress(open(DBP,'rb').read()[16:])
E={pid:o for _,o,pid,_ in p.jogadores(d)}; D={struct.unpack_from('<I',pl,k*312+8)[0]:k*312 for k in range(len(pl)//312)}
def bits(buf,o,b,w): return (int.from_bytes(buf[o:o+312],'little')>>b)&((1<<w)-1)
JA={**json.load(open('fc/obs1.json')), **json.load(open('fc/novos.json')), 'Fernando Morientes':1}   # já calibrados pelo valor real
out={}; linhas=[]
for l in open('fc/site_rosters.tsv',encoding='utf8'):
    _,nome,ov,_,pes,t=l.rstrip('\n').split('\t'); pid={'Coutinho':42641}.get(nome,int(pes or 0)); ov=int(ov)
    if not pid or nome in JA or (pid not in E and pid not in D): continue
    if pid in E and len({bits(d,E[pid],s,7) for _,s in ATRIBUTOS[:20]})>3:
        a=[bits(d,E[pid],s,7) for _,s in ATRIBUTOS]; pos=bits(d,E[pid],269,4)
    else: a=[bits(pl,D[pid],b,6)+40 for b,_ in ATRIBUTOS]; pos=bits(pl,D[pid],434,4)
    f=F[GRP[pos]]; est=sum(w*x for w,x in zip(f['p'],a))+f['c']
    linhas.append((t,nome,ov,est))
    if abs(ov-est)>=0.8: out[f"{nome} ({t})"]=[pid,round(est,2),ov]
json.dump(out,open('fc/obs_todos.json','w',encoding='utf8'),ensure_ascii=False)
print(len(linhas),'jogadores;',sum(1 for x in linhas if x[2]-x[3]>=0.8),'abaixo do site;',sum(1 for x in linhas if x[3]-x[2]>=0.8),'acima;',sum(1 for x in linhas if abs(x[2]-x[3])<0.8),'ok')
