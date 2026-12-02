"""
empacotar.py  --  Editor PES

Monta o pacote para baixar pela release do GitHub: o código do editor E um Python próprio (o "embeddable" oficial
+ o tkinter, que ele não traz), para quem baixa não precisar instalar nada.

Gera, em dist/:
  EditorPES-v<versao>.zip   -> o pacote completo (primeiro download)
  codigo.zip                -> só o código; é o que o botão "Atualizar" do editor baixa

Normalmente quem roda é o GitHub (.github/workflows/release.yml), quando você publica uma tag:
  git tag v1.0.0  e  git push origin v1.0.0

Para testar aqui:
  python empacotar.py 1.0.0

Entram só os arquivos que estão no git (git ls-files): caminhos.ini, dados/site.json (o token), backups e o save
ficam de fora sozinhos.
"""

import argparse
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

PASTA_PROJETO = Path(__file__).resolve().parent
PASTA_BUILD = PASTA_PROJETO / "build"
PASTA_DIST = PASTA_PROJETO / "dist"
NOME = "EditorPES"

# Do git, mas não servem para quem só usa.
FORA_DO_PACOTE = (".github/", ".gitignore", "empacotar.py", "testes/", "referencia/scripts/")

URL_PYTHON = "https://www.python.org/ftp/python/{v}/python-{v}-embed-amd64.zip"

# O tkinter do Python instalado: a pasta Lib/tkinter e estes arquivos de DLLs/ (no 3.14 o Tcl/Tk 9 já leva as
# bibliotecas dele dentro das DLLs; se houver a pasta tcl/, de versões antigas, ela vai junto).
DLLS_TKINTER = ("_tkinter.pyd", "tcl*.dll", "tk*.dll", "tcl*tk*.dll", "libtommath.dll", "zlib1.dll")

LEIA_ME = """\
EDITOR PES 2021  -  versao {versao}

1. Descompacte esta pasta onde quiser (ex.: D:\\PES\\EditorPES). Evite "Arquivos de Programas": o editor grava
   dados e backups aqui dentro.
2. Ponha em dados\\site.json o endereco e o token do site (quem cuida do site passa o arquivo para voce):
   {{"url": "https://cbfv-app.onrender.com", "token": "..."}}
3. Dois cliques em "Abrir Editor PES.bat". Na primeira vez o editor cria o caminhos.ini sozinho, acha o save
   (mesmo com o Documentos no OneDrive ou em outro disco) e, o que nao achar, pergunta numa janela: o save
   (EDIT00000000), a pasta do PES 2021 e a do PES2021 Player Data Editor. Fica gravado no caminhos.ini.

O PES2021 Player Data Editor (decrypter21.exe / encrypter21.exe) e de terceiros: baixe a parte.
Com o Auto_PES21, ponha a pasta deste editor em [editor] pasta = ... no caminhos.ini dele.

Versao nova: o editor avisa no topo da janela; clique em "Atualizar" e ele se atualiza sozinho e abre de novo.
(Ou baixe o zip novo na pagina de releases e descompacte POR CIMA desta pasta.) caminhos.ini, dados\\site.json e
os backups continuam como estao. Os caminhos podem ser trocados no botao "Configurar...".

Se o Windows disser "O Windows protegeu o computador": "Mais informacoes" e "Executar assim mesmo".
"""


def limpar(pasta: Path) -> None:
    if pasta.exists():
        try:
            shutil.rmtree(pasta)
        except OSError as erro:
            sys.exit(f"ERRO: não consegui apagar {pasta} (aberta em outro programa?): {erro}")


def arquivos_do_git() -> list[str]:
    saida = subprocess.run(["git", "ls-files", "-z"], cwd=PASTA_PROJETO, check=True,
                           capture_output=True).stdout.decode("utf-8")
    nomes = [n for n in saida.split("\0") if n]
    return sorted(n for n in nomes
                  if not any(n == f or n.startswith(f) for f in FORA_DO_PACOTE)
                  and (PASTA_PROJETO / n).is_file())


def baixar(url: str, destino: Path) -> Path:
    if destino.is_file():
        return destino
    destino.parent.mkdir(parents=True, exist_ok=True)
    print(f"Baixando {url}")
    temporario = destino.with_suffix(".part")
    pedido = urllib.request.Request(url, headers={"User-Agent": "EditorPES-empacotar"})
    with urllib.request.urlopen(pedido, timeout=120) as r, open(temporario, "wb") as f:
        shutil.copyfileobj(r, f)
    temporario.replace(destino)
    return destino


def montar_python(pasta: Path, versao_python: str) -> None:
    """Python 'embeddable' oficial + o tkinter deste Python (mesma versão: a DLL do tkinter é da versão)."""
    zip_python = baixar(URL_PYTHON.format(v=versao_python),
                        PASTA_BUILD / "cache" / f"python-{versao_python}-embed-amd64.zip")
    with zipfile.ZipFile(zip_python) as z:
        z.extractall(pasta)
    # Sem o ._pth o Python acha a biblioteca padrão pelo pythonXY.zip ao lado do .exe e o resto em Lib/, como um
    # Python normal (é onde vai o tkinter).
    for pth in pasta.glob("python*._pth"):
        pth.unlink()
    base = Path(sys.base_prefix)
    shutil.copytree(base / "Lib" / "tkinter", pasta / "Lib" / "tkinter",
                    ignore=shutil.ignore_patterns("__pycache__", "test*"))
    copiados = set()
    for padrao in DLLS_TKINTER:
        for arq in (base / "DLLs").glob(padrao):
            if arq.name not in copiados:
                shutil.copy2(arq, pasta / arq.name)
                copiados.add(arq.name)
    if "_tkinter.pyd" not in copiados:
        sys.exit(f"ERRO: não achei o _tkinter.pyd em {base / 'DLLs'}")
    if (base / "tcl").is_dir():
        shutil.copytree(base / "tcl", pasta / "tcl")
    # Se o PC tiver outro Python 3.x igual, as bibliotecas "do usuário" dele não entram no caminho.
    (pasta / "Lib" / "site-packages").mkdir(parents=True, exist_ok=True)
    (pasta / "Lib" / "site-packages" / "sitecustomize.py").write_text(
        "# Gerado pelo empacotar.py: o Python do pacote usa so as bibliotecas dele.\n"
        "import site, sys\n"
        "if site.USER_SITE in sys.path:\n"
        "    sys.path.remove(site.USER_SITE)\n", encoding="utf-8")
    print(f"tkinter junto: {', '.join(sorted(copiados))}")


def conferir(pasta_pacote: Path) -> None:
    """Roda o Python do pacote: tkinter com Tk de verdade e o editor importando (sem abrir o save)."""
    teste = ("import sys, tkinter; r = tkinter.Tk(); r.withdraw(); v = r.tk.call('info', 'patchlevel'); r.destroy(); "
             "sys.path.insert(0, '.'); import editor.app, editor.escalacoes, aplicar_escalacoes; "
             "print(sys.version.split()[0], 'Tk', v)")
    resultado = subprocess.run([str(pasta_pacote / "python" / "python.exe"), "-c", teste],
                               capture_output=True, text=True, cwd=pasta_pacote)
    if resultado.returncode != 0:
        sys.exit(f"ERRO: o Python do pacote não abriu o editor:\n{resultado.stderr}")
    print(f"Python do pacote ok: {resultado.stdout.strip()}")


# Nunca no zip: são de cada PC, e "descompactar por cima" apagaria os de quem atualiza. (O conferir() abre o
# editor, que cria o caminhos.ini na pasta do pacote.)
NUNCA_NO_ZIP = {Path("caminhos.ini"), Path("dados") / "site.json"}


def zipar(pasta: Path, destino: Path, raiz: str) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for arquivo in sorted(pasta.rglob("*")):
            relativo = arquivo.relative_to(pasta)
            if relativo in NUNCA_NO_ZIP or (relativo.parts and relativo.parts[0] == "backups"):
                continue
            if arquivo.is_file() and "__pycache__" not in arquivo.parts:
                z.write(arquivo, str(Path(raiz) / arquivo.relative_to(pasta)))
    print(f"  {destino.relative_to(PASTA_PROJETO)}  ({destino.stat().st_size / 1024**2:.1f} MB)")


def main() -> int:
    parser = argparse.ArgumentParser(description="Monta o pacote do Editor PES.")
    parser.add_argument("versao", help="ex.: 1.2.0 (o v da tag pode vir junto)")
    parser.add_argument("--python", default=sys.version.split()[0],
                        help="versão do Python embutido (padrão e recomendado: a deste Python, por causa do tkinter)")
    args = parser.parse_args()
    versao = args.versao.lstrip("vV")
    if not versao[:1].isdigit():
        sys.exit(f"versão inválida: {args.versao}")

    arquivos = arquivos_do_git()
    if "EditorPES.pyw" not in arquivos or "aplicar_escalacoes.py" not in arquivos:
        sys.exit("ERRO: EditorPES.pyw e aplicar_escalacoes.py precisam estar no git")

    pacote = PASTA_BUILD / NOME
    limpar(pacote)
    for nome in arquivos:
        destino = pacote / nome
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(PASTA_PROJETO / nome, destino)
    (pacote / "VERSAO").write_text(versao + "\n", encoding="utf-8")
    (pacote / "VERSAO_PYTHON").write_text(args.python + "\n", encoding="utf-8")
    # A lista dos arquivos de código: o "Atualizar" do editor troca só estes (editor/atualizar.py).
    (pacote / "MANIFESTO.txt").write_text("\n".join(arquivos) + "\n", encoding="utf-8")
    (pacote / "LEIA-ME.txt").write_text(LEIA_ME.format(versao=versao), encoding="utf-8")
    print(f"Versão {versao}: {len(arquivos)} arquivos")

    # codigo.zip: só o código, para o "Atualizar" de dentro do editor.
    codigo = PASTA_BUILD / "codigo"
    limpar(codigo)
    for nome in arquivos + ["VERSAO", "VERSAO_PYTHON", "MANIFESTO.txt"]:
        destino = codigo / nome
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(pacote / nome, destino)

    montar_python(pacote / "python", args.python)
    conferir(pacote)

    limpar(PASTA_DIST)
    zipar(pacote, PASTA_DIST / f"{NOME}-v{versao}.zip", raiz=NOME)
    zipar(codigo, PASTA_DIST / "codigo.zip", raiz="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
