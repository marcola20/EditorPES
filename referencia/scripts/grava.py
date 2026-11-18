# Grava fc/novo_data.dat (save) e fc/novo_player.dec (banco) com backup e conferência.
import sys, os, tempfile, shutil, zlib, struct, datetime; sys.path.insert(0, r'D:/PES/EditorPlanilha'); import pes_planilha as p
import subprocess
if subprocess.run(['powershell','-c',"if (Get-Process | Where-Object { $_.ProcessName -match 'PES2021|Player Data Editor' }) { exit 1 }"]).returncode:
    sys.exit('PES ou editor aberto — não gravo')
tmp=tempfile.mkdtemp(); atual=open(p.descriptografar(tmp),'rb').read()
assert atual==open('cur.dat','rb').read(), 'o save mudou desde a leitura — não gravo'
agora=datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
DBP=r'D:/PES/eFootball PES 2021/PES 2009 Remake/livecpk/PES 2008/Database/common/etc/pesdb/Player.bin'
shutil.copy2(p.SAVE, rf'D:/PES/EditorPlanilha/backups/EDIT00000000_{agora}'); shutil.copy2(DBP, rf'D:/PES/EditorPlanilha/backups/Player.bin_{agora}')
novo=open('fc/novo_data.dat','rb').read()
assert not [i for i in range(len(atual)) if atual[i]!=novo[i] and i>=0x9d4648], 'mudança fora da área de jogadores'
with tempfile.TemporaryDirectory() as t2:
    dat=p.descriptografar(t2); open(dat,'wb').write(novo)
    p.rodar('encrypter21.exe','out','EDIT_novo',cwd=t2); p.rodar('decrypter21.exe','EDIT_novo','check',cwd=t2)
    assert open(os.path.join(t2,'check','data.dat'),'rb').read()==novo
    shutil.copy2(os.path.join(t2,'EDIT_novo'),p.SAVE)
orig=open(DBP,'rb').read(); pl=open('fc/novo_player.dec','rb').read(); comp=zlib.compress(pl,9)
nb=orig[:8]+struct.pack('<II',len(comp),len(pl))+comp; assert zlib.decompress(nb[16:])==pl; open(DBP,'wb').write(nb)
open('cur.dat','wb').write(novo); print('gravado', agora)
