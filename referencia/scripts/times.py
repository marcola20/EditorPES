# Iguala os elencos do jogo aos do site e sobe o overall de quem está abaixo.  python fc/times.py [aplicar]
exec(open('fc/sport.py',encoding='utf8').read())
import sys, shutil, datetime, os
APLICAR = len(sys.argv) > 1 and sys.argv[1] == 'aplicar'
ALVO = {'Botafogo':1246,'Corinthians':1247,'Coritiba':1931,'Cruzeiro':274,'Figueirense':1932,'Flamengo':1248,
        'Fluminense':1249,'Grêmio':1250,'Internacional':1252,'Juventude':5137,'Náutico':1935,'Palmeiras':137,
        'Paraná':2464,'Santos':1254,'Sport':1936,'São Paulo':1255,'Vasco':136,'Vitória':1937}
rel=[]
# ---------- elencos
blocos={}
for tid,(off,ids) in ROS.items():
    b=d[off:off+284]
    nums=struct.unpack_from('<40H',b,164); flags=list(b[244:284])
    n=sum(1 for x in ids if x)
    assert all(ids[i] for i in range(n)) and not any(ids[n:]), f'time {tid} com buraco na lista'
    blocos[tid]=dict(off=off,slots=[[ids[i],nums[i],flags[i]] for i in range(n)])
FEITOS={'Santos','Cruzeiro','Fluminense','Botafogo','Vitória','Coritiba','Figueirense'}  # já editados à mão: o jogo é a verdade
# Nos times já feitos, quem sobrar dos dois lados é o mesmo jogador com outro ID (ex.: Coutinho x Philippe Coutinho)
correcoes={}
for t in FEITOS:
    jogo=[x for x in ROS[ALVO[t]][1] if x]
    sobra_site=[s for s in site[t] if s['pes'] not in jogo]; sobra_jogo=[x for x in jogo if x not in {s['pes'] for s in site[t]}]
    for s in sobra_site:
        c=next((x for x in sobra_jogo if B.get(x,{}).get('p')==B.get(s['pes'],{}).get('p')),None) or (sobra_jogo[0] if len(sobra_jogo)==1 else None)
        if c: correcoes[s['nome']]=(s['pes'],c); s['pes']=c; sobra_jogo.remove(c)
destino={}; sem_id=[]
for t,L in site.items():
    for s in L:
        if not s['pes']: sem_id.append((t,s['nome'])); continue
        assert s['pes'] not in destino, f"{s['nome']} em dois times do site"
        destino[s['pes']]=ALVO[t]
def pos(pid): return B[pid]['p'] if pid in B else -1
def nome_j(pid): return B[pid]['n'] if pid in B else str(pid)
mudados=set()
for t,tid in ALVO.items():
    bl=blocos[tid]; quero=[pid for pid,dt in destino.items() if dt==tid]
    atuais=[s[0] for s in bl['slots']]
    sai=[x for x in atuais if x not in quero]; entra=[x for x in quero if x not in atuais]
    if not sai and not entra: rel.append(f'{t}: já igual ao site ({len(atuais)})'); continue
    mudados.add(tid)
    livres=[i for i,s in enumerate(bl['slots']) if s[0] in sai]
    pend=list(entra)
    for i in list(livres):            # mesma posição primeiro
        c=next((x for x in pend if pos(x)==pos(bl['slots'][i][0])),None)
        if c: bl['slots'][i][0]=c; bl['slots'][i][2]=1; pend.remove(c); livres.remove(i)
    for i in list(livres):
        if pend: bl['slots'][i][0]=pend.pop(0); bl['slots'][i][2]=1; livres.remove(i)
    bl['slots']=[s for i,s in enumerate(bl['slots']) if i not in livres]
    usados={s[1] for s in bl['slots']}
    for x in pend:
        num=next(n for n in list(range(2,100))+[1] if n not in usados); usados.add(num); bl['slots'].append([x,num,1])
    rel.append(f"{t}: saem {len(sai)} {[nome_j(x) for x in sai]} | entram {len(entra)} {[nome_j(x) for x in entra]}")
# tirar dos clubes antigos
for pid,tid in destino.items():
    for ot,bl in blocos.items():
        if ot==tid or ot in SELECOES: continue
        if any(s[0]==pid for s in bl['slots']):
            bl['slots']=[s for s in bl['slots'] if s[0]!=pid]; mudados.add(ot)
            if ot not in ALVO.values(): rel.append(f'  {nome_j(pid)} sai de {TN.get(ot)}')
for tid in mudados:
    bl=blocos[tid]; n=len(bl['slots']); assert n<=40, f'{TN.get(tid)} com mais de 40'
    ids=[s[0] for s in bl['slots']]+[0]*(40-n); nums=[s[1] for s in bl['slots']]+[0]*(40-n)
    flags=[s[2] for s in bl['slots']]+[0]*(40-n)
    d[bl['off']+4:bl['off']+164]=struct.pack('<40I',*ids)
    d[bl['off']+164:bl['off']+244]=struct.pack('<40H',*nums)
    d[bl['off']+244:bl['off']+284]=bytes(flags)
tam=sorted((len(blocos[t]['slots']),TN.get(t)) for t in mudados if t not in ALVO.values())
rel.append(f'\nCLUBES QUE CEDERAM JOGADORES (tamanho final): {tam}')
# ---------- overall
pl=bytearray(zlib.decompress(open(DBP,'rb').read()[16:]))
DBOFF={struct.unpack_from('<I',pl,k*312+8)[0]:k*312 for k in range(len(pl)//312)}
from gerar_consts import ATRIBUTOS
def ler_db(off,b,w): return (int.from_bytes(pl[off:off+312],'little')>>b)&((1<<w)-1)
def esc(buf,off,b,w,val):
    v=int.from_bytes(buf[off:off+312],'little'); m=((1<<w)-1)<<b
    buf[off:off+312]=((v&~m)|((val<<b)&m)).to_bytes(312,'little')
subidas=[]
for t,L in site.items():
    for s in L:
        pid=s['pes']
        if not pid or pid not in B: continue
        a=B[pid]['a'][:]; p0=B[pid]['p']; est=estimar(a,p0)
        if s['ov']-est<2: continue
        w=W[GRUPO[p0]][:-1]; imp=[i for i in range(25) if w[i]>0.02]
        k=0; novo=a
        while estimar(novo,p0)<s['ov']-0.5 and k<30:
            k+=1; novo=[min(99,a[i]+k) if i in imp else a[i] for i in range(25)]
        subidas.append((s['nome'],t,s['ov'],round(est),round(estimar(novo,p0)),k,pid))
        if pid in EDIT:
            o,_=EDIT[pid]
            for i,(bdb,bsave) in enumerate(ATRIBUTOS): esc(d,o,bsave,7,novo[i])
        if pid in DBOFF:
            o=DBOFF[pid]
            for i,(bdb,bsave) in enumerate(ATRIBUTOS): esc(pl,o,bdb,6,novo[i]-40)
rel.append(f'\nOVERALL: {len(subidas)} jogadores sobem')
for x in sorted(subidas,key=lambda x:x[1]): rel.append(f'  {x[1]:13} {x[0][:22]:22} site {x[2]} | jogo ~{x[3]} -> ~{x[4]} (+{x[5]} nos atributos da posição)')
if sem_id: rel.append(f'\nSEM ID DO PES (não mexi): {sem_id}')
open('fc/relatorio_times.txt','w',encoding='utf8').write('\n'.join(rel))
print('\n'.join(rel))
if APLICAR:
    agora=datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
    os.makedirs(r'D:/PES/EditorPlanilha/backups',exist_ok=True)
    shutil.copy2(p.SAVE, rf'D:/PES/EditorPlanilha/backups/EDIT00000000_{agora}')
    shutil.copy2(DBP, rf'D:/PES/EditorPlanilha/backups/Player.bin_{agora}')
    open('fc/novo_data.dat','wb').write(d); open('fc/novo_player.dec','wb').write(pl)
    print('backups feitos:',agora)
