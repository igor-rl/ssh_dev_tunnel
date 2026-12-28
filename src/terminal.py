"""
terminal.py — Abre um shell SSH interativo direto no servidor remoto.

Substitui o antigo `cmd_tunnel`: reaproveita o mesmo registro de servidores,
senhas e túnel já usados pelos recursos IDE/IA. Ao sair do shell (exit ou
Ctrl+D), o túnel é encerrado automaticamente pelo chamador.

O ssh roda atrás de um pseudo-terminal local para o Ctrl+G poder colar o
usuário/token do GitHub no prompt do git, sem gravar nada no servidor.
"""
import fcntl, os, posixpath, pty, select, shlex, signal, subprocess, sys, termios, tty
from src.config import normalize_root
from src.ui import C, DIV
from src.github import load_credentials, prompt_kind

PASTE_KEY = b"\x07"  # Ctrl+G


def _copy_window_size(fd: int) -> None:
    try:
        size = fcntl.ioctl(sys.stdin.fileno(), termios.TIOCGWINSZ, b"\0" * 8)
        fcntl.ioctl(fd, termios.TIOCSWINSZ, size)
    except OSError:
        pass


def _paste_for(output_tail: bytes) -> bytes | None:
    """
    Bytes a enviar quando o usuário aperta Ctrl+G, ou None se o git não está
    pedindo nada (aí a tecla segue normalmente para o servidor).
    """
    kind = prompt_kind(output_tail)
    if not kind:
        return None
    user, token = load_credentials()
    value = user if kind == "user" else token
    if not value:
        os.write(sys.stdout.fileno(), b"\a\r\n[tunnel] GitHub nao configurado: cadastre no "
                                      b"menu 'GitHub' da pagina inicial.\r\n")
        return b""
    # Ctrl+U descarta o que já tiver sido digitado nesse prompt.
    return b"\x15" + value.encode("utf-8") + b"\r"


def _run_with_paste(cmd: list[str]) -> None:
    """Executa `cmd` num pty, repassando teclado e tela, com o atalho de colagem."""
    stdin, stdout = sys.stdin.fileno(), sys.stdout.fileno()
    pid, master = pty.fork()
    if pid == 0:
        try:
            os.execvp(cmd[0], cmd)
        finally:
            os._exit(127)

    old_tty   = termios.tcgetattr(stdin)
    old_winch = signal.signal(signal.SIGWINCH, lambda *_: _copy_window_size(master))
    _copy_window_size(master)
    os.set_blocking(master, False)

    tail    = b""  # fim da saída remota, para reconhecer o prompt
    pending = b""  # teclado ainda não entregue ao ssh
    try:
        tty.setraw(stdin)
        while True:
            readers = [master] if pending else [master, stdin]
            ready, writable, _ = select.select(readers, [master] if pending else [], [])

            if writable:
                pending = pending[os.write(master, pending):]

            if master in ready:
                try:
                    data = os.read(master, 65536)
                except OSError:
                    break
                if not data:
                    break
                tail = (tail + data)[-1024:]
                while data:
                    data = data[os.write(stdout, data):]

            if stdin in ready:
                data = os.read(stdin, 1024)
                if not data:
                    break
                if data == PASTE_KEY:
                    paste = _paste_for(tail)
                    if paste is not None:
                        data = paste
                        if paste:
                            # Um Ctrl+G por prompt. Não apaga o histórico: o git
                            # antigo precisa do "Username:" acima do "Password:".
                            tail += b"\0"
                pending += data
    finally:
        termios.tcsetattr(stdin, termios.TCSADRAIN, old_tty)
        signal.signal(signal.SIGWINCH, old_winch)
        os.close(master)
        os.waitpid(pid, 0)


def _start_in(root: str) -> list[str]:
    """
    Argumentos extras do ssh para o shell já abrir no Path Remoto da conexão.
    Sem path ("/"), mantém o login padrão (home do usuário).
    """
    path = posixpath.normpath(normalize_root(root))  # "/../../opt/x" → "/opt/x"
    if path.strip("/") == "":
        return []
    quoted  = shlex.quote(path)
    warning = shlex.quote(f"[tunnel] nao foi possivel entrar em {path}")
    return [f'cd -- {quoted} || echo {warning}; exec "${{SHELL:-/bin/bash}}" -l']


def open_shell(server: dict, local_pem: str, tunnel_port: int,
                breadcrumb: str, draw_header_fn) -> None:
    user, token = load_credentials()
    if user and token:
        github_hint = f"GitHub: Ctrl+G cola usuário/token no prompt do git ({user})."
    else:
        github_hint = "GitHub: não configurado (menu 'GitHub' na página inicial)."

    draw_header_fn(breadcrumb, server)
    print(f"\n  {C.SUCCESS}{C.BOLD}● TERMINAL{C.RESET}  {C.DIM}localhost:{tunnel_port}{C.RESET}\n")
    print(DIV())
    print(f"\n  {C.DIM}Digite 'exit' ou Ctrl+D para sair e encerrar o túnel.{C.RESET}")
    print(f"  {C.DIM}{github_hint}{C.RESET}\n")
    print(DIV())
    print()

    cmd = [
        "ssh", "-p", str(tunnel_port),
        "-o", "HostKeyAlgorithms=+ssh-rsa", "-o", "PubkeyAcceptedKeyTypes=+ssh-rsa",
        "-o", "StrictHostKeyChecking=no",
        "-i", local_pem,
        f"{server['user']}@127.0.0.1",
    ]
    start = _start_in(server.get("root", "/"))
    if start:
        cmd[1:1] = ["-t"]  # com comando remoto, o ssh só aloca terminal se pedir
        cmd += start
    if sys.stdin.isatty() and sys.stdout.isatty():
        sys.stdout.flush()
        _run_with_paste(cmd)
    else:
        subprocess.run(cmd)
