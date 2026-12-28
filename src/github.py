"""
github.py — Usuário e token do GitHub, guardados só nesta máquina (vault).

Nada é gravado no servidor remoto: no recurso Terminal, o Ctrl+G "digita" o
valor no prompt que o git acabou de exibir (ver terminal.py).
"""
import re, time
from src.ui import C, BACK, interactive_menu, safe_input, safe_getpass, ask_yes_no
from src.vault import get_secret, save_secret, delete_secret

GITHUB_OPTION = "⚿  GitHub (usuário e token)"

USER_KEY  = "github:user"
TOKEN_KEY = "github:token"

# Só a última linha da tela, inteira, e só para github.com. Se houver qualquer
# coisa antes ou depois (ex: o prompt do shell), nada é colado.
_USER_PROMPT = re.compile(rb"^Username for 'https://github\.com(?:/[^']*)?': ?$")
_PASS_PROMPT = re.compile(
    rb"^Password for 'https://(?:[^'/\\?#\s]*@)?github\.com(?:/[^']*)?': ?$")


# Git antigo (1.7) pergunta só "Username: " e "Password: ", sem citar o host.
# A senha só é reconhecida logo abaixo desse "Username:", para um "Password:"
# solto (sudo, mysql...) não receber o token.
_OLD_USER_PROMPT = re.compile(rb"^Username: $")
_OLD_USER_LINE   = re.compile(rb"^Username: ")


def load_credentials() -> tuple[str, str]:
    return get_secret(USER_KEY) or "", get_secret(TOKEN_KEY) or ""


def prompt_kind(output_tail: bytes) -> str | None:
    """Retorna 'user', 'token' ou None conforme o que o git está pedindo agora."""
    lines = re.split(rb"[\r\n]+", output_tail)
    line  = lines[-1]
    if _USER_PROMPT.match(line) or _OLD_USER_PROMPT.match(line):
        return "user"
    if _PASS_PROMPT.match(line):
        return "token"
    if line == b"Password: " and len(lines) > 1 and _OLD_USER_LINE.match(lines[-2]):
        return "token"
    return None


# ─── Tela de cadastro / edição ───────────────────────────────────
def _mask(token: str) -> str:
    if not token:
        return "(não definido)"
    return "••••••••" + (token[-4:] if len(token) >= 12 else "")


def _ask_user(draw_header_fn, current: str) -> None:
    draw_header_fn("GitHub")
    print(f"\n  {C.DIM}ENTER sem alterar mantém o valor atual.{C.RESET}")
    value = safe_input(f"\n  {C.LABEL}Usuário (ou e-mail):{C.RESET}  ", prefill=current).strip()
    if value and value != current:
        save_secret(USER_KEY, value)


def _ask_token(draw_header_fn) -> None:
    draw_header_fn("GitHub")
    print(f"\n  {C.DIM}Cole o token e pressione ENTER. Vazio mantém o atual.{C.RESET}")
    value = safe_getpass(f"\n  {C.WARN}Token:{C.RESET}  ").strip()
    if value:
        save_secret(TOKEN_KEY, value)
        print(f"  {C.SUCCESS}✔  Token salvo localmente.{C.RESET}")
        time.sleep(0.8)


def github_screen(draw_header_fn) -> None:
    """Define, edita ou remove as credenciais usadas por todas as conexões."""
    idx = 0
    while True:
        user, token = load_credentials()
        opts = [
            f"Usuário      │  {user or '(não definido)'}",
            f"Token        │  {_mask(token)}",
            "⊘  Remover credenciais",
            "← Voltar",
        ]
        idx = interactive_menu(opts, "GitHub — usuário e token", "GitHub",
                               footer_hint="ENTER  definir / editar",
                               draw_header_fn=draw_header_fn, initial=idx,
                               allow_back=True)
        if idx == 0:
            _ask_user(draw_header_fn, user)
        elif idx == 1:
            _ask_token(draw_header_fn)
        elif idx == 2:
            draw_header_fn("GitHub")
            if ask_yes_no("Remover usuário e token do GitHub desta máquina?"):
                delete_secret(USER_KEY)
                delete_secret(TOKEN_KEY)
        elif idx == BACK or idx == 3:
            return
