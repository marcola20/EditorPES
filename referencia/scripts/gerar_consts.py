import re
src=open(r'C:/Users/Marcola/source/repos/Fc25_Draft/scripts/pes/gerar_base_pes.py',encoding='utf-8').read()
ATRIBUTOS=eval(re.search(r'ATRIBUTOS = \[(.*?)\n\]',src,re.S).group(0).split('=',1)[1])
