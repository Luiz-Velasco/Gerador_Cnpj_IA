import threading
import tkinter as tk
from tkinter import messagebox
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from scripts.gerar_massa import (
    TIPOS_INFO,
    ERROS_INVALIDOS_INFO,
    gerar_prompt,
    gerar_massa,
    salvar_txt,
    salvar_json,
    salvar_csv,
)


def _nome_tipo(tipo: str) -> str:
    info = TIPOS_INFO.get(tipo)
    return info["nome"] if info else tipo


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()

        self.title("Gerador de Massa CNPJ (Gemini)")
        self.geometry("720x520")

        self._var_tipo_1 = tk.BooleanVar(value=True)
        self._var_tipo_2 = tk.BooleanVar(value=False)
        self._var_tipo_3 = tk.BooleanVar(value=False)
        self._var_formatado = tk.BooleanVar(value=True)
        self._var_qtd_por_tipo = tk.StringVar(value="10")
        self._var_output_format = tk.StringVar(value="txt")

        self._invalid_vars: dict[str, tk.StringVar] = {}
        self._var_total_invalidos = tk.StringVar(value="0")

        self._last_output_path: str | None = None

        self._build_ui()

    def _build_ui(self) -> None:
        root = ttk.Frame(self, padding=12)
        root.pack(fill=tk.BOTH, expand=True)

        title = ttk.Label(
            root,
            text="Gerador de Massa CNPJ (IA Gemini)",
            font=("Segoe UI", 14, "bold"),
        )
        title.pack(anchor="w")

        # Tipos
        tipos_box = ttk.LabelFrame(root, text="Tipos de massa", padding=10)
        tipos_box.pack(fill=tk.X, pady=(10, 0))

        ttk.Checkbutton(
            tipos_box,
            text=f"1 - {_nome_tipo('1')}",
            variable=self._var_tipo_1,
        ).pack(anchor="w")
        ttk.Checkbutton(
            tipos_box,
            text=f"2 - {_nome_tipo('2')}",
            variable=self._var_tipo_2,
        ).pack(anchor="w")
        ttk.Checkbutton(
            tipos_box,
            text=f"3 - {_nome_tipo('3')}",
            variable=self._var_tipo_3,
        ).pack(anchor="w")

        # Config
        cfg_box = ttk.LabelFrame(root, text="Configuração", padding=10)
        cfg_box.pack(fill=tk.X, pady=(10, 0))

        row = ttk.Frame(cfg_box)
        row.pack(fill=tk.X)

        ttk.Label(row, text="Quantidade por tipo (tipos 1 e 3):").pack(side=tk.LEFT)
        qtd_entry = ttk.Entry(row, textvariable=self._var_qtd_por_tipo, width=10)
        qtd_entry.pack(side=tk.LEFT, padx=(8, 16))

        ttk.Checkbutton(
            row,
            text="Aplicar formatação (pontos/traços) em TODOS",
            variable=self._var_formatado,
        ).pack(side=tk.LEFT)

        fmt_row = ttk.Frame(cfg_box)
        fmt_row.pack(fill=tk.X, pady=(8, 0))
        ttk.Label(fmt_row, text="Formato de saída:").pack(side=tk.LEFT)
        ttk.Radiobutton(fmt_row, text="TXT", value="txt", variable=self._var_output_format).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Radiobutton(fmt_row, text="JSON", value="json", variable=self._var_output_format).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Radiobutton(fmt_row, text="CSV", value="csv", variable=self._var_output_format).pack(side=tk.LEFT, padx=(8, 0))

        # Distribuição de inválidos (Tipo 2)
        self._invalid_box = ttk.LabelFrame(
            root, text="Distribuição de inválidos (Tipo 2)", padding=10
        )
        self._invalid_box.pack(fill=tk.X, pady=(10, 0))

        grid = ttk.Frame(self._invalid_box)
        grid.pack(fill=tk.X)

        for i, (_, label) in enumerate(ERROS_INVALIDOS_INFO):
            var = tk.StringVar(value="0")
            var.trace_add("write", lambda *_: self._recalc_total_invalidos())
            self._invalid_vars[label] = var

            ttk.Label(grid, text=label + ":").grid(row=i // 2, column=(i % 2) * 2, sticky="w", padx=(0, 8), pady=2)
            ttk.Entry(grid, textvariable=var, width=8).grid(row=i // 2, column=(i % 2) * 2 + 1, sticky="w", padx=(0, 16), pady=2)

        total_row = ttk.Frame(self._invalid_box)
        total_row.pack(fill=tk.X, pady=(8, 0))
        ttk.Label(total_row, text="Total de inválidos (tipo 2):").pack(side=tk.LEFT)
        ttk.Label(total_row, textvariable=self._var_total_invalidos).pack(side=tk.LEFT, padx=(6, 0))

        # Habilita/desabilita box conforme seleção do tipo 2
        self._var_tipo_2.trace_add("write", lambda *_: self._sync_invalid_box_state())
        self._sync_invalid_box_state()

        # Ações
        actions = ttk.Frame(root)
        actions.pack(fill=tk.X, pady=(10, 0))

        self._btn_run = ttk.Button(actions, text="Gerar", command=self._on_run)
        self._btn_run.pack(side=tk.LEFT)

        self._btn_clear = ttk.Button(actions, text="Limpar campos", command=self._on_clear)
        self._btn_clear.pack(side=tk.LEFT, padx=(8, 0))

        self._btn_open = ttk.Button(
            actions, text="Abrir arquivo gerado", command=self._on_open_output, state=tk.DISABLED
        )
        self._btn_open.pack(side=tk.LEFT, padx=(8, 0))

        self._status = ttk.Label(actions, text="")
        self._status.pack(side=tk.LEFT, padx=(12, 0))

        # Log
        log_box = ttk.LabelFrame(root, text="Log", padding=10)
        log_box.pack(fill=tk.BOTH, expand=True, pady=(10, 0))

        self._log = ScrolledText(log_box, height=12, wrap=tk.WORD)
        self._log.pack(fill=tk.BOTH, expand=True)
        self._log.configure(state=tk.DISABLED)

        self._append_log("Dica: a chave pode ficar em cnpj_generator/.env (GOOGLE_API_KEY=...).")

    def _sync_invalid_box_state(self) -> None:
        enabled = bool(self._var_tipo_2.get())
        state = "normal" if enabled else "disabled"

        try:
            for child in self._invalid_box.winfo_children():
                for sub in child.winfo_children():
                    try:
                        sub.configure(state=state)
                    except Exception:
                        pass
                try:
                    child.configure(state=state)
                except Exception:
                    pass
        except Exception:
            pass

        self._recalc_total_invalidos()

    def _recalc_total_invalidos(self) -> None:
        total = 0
        for label, var in self._invalid_vars.items():
            try:
                n = int(var.get().strip() or "0")
                if n < 0:
                    n = 0
            except Exception:
                n = 0
            total += n
        self._var_total_invalidos.set(str(total))

    def _get_selected_types(self) -> list[str]:
        tipos: list[str] = []
        if self._var_tipo_1.get():
            tipos.append("1")
        if self._var_tipo_2.get():
            tipos.append("2")
        if self._var_tipo_3.get():
            tipos.append("3")
        return tipos

    def _append_log(self, text: str) -> None:
        self._log.configure(state=tk.NORMAL)
        self._log.insert(tk.END, text + "\n")
        self._log.see(tk.END)
        self._log.configure(state=tk.DISABLED)

    def _set_busy(self, busy: bool) -> None:
        self._btn_run.configure(state=(tk.DISABLED if busy else tk.NORMAL))
        self._btn_clear.configure(state=(tk.DISABLED if busy else tk.NORMAL))
        self._status.configure(text=("Gerando..." if busy else ""))

    def _on_clear(self) -> None:
        # Campos principais
        self._var_qtd_por_tipo.set("10")

        # Campos de inválidos
        for var in self._invalid_vars.values():
            var.set("0")

        self._recalc_total_invalidos()

        # Estado de saída
        self._last_output_path = None
        self._btn_open.configure(state=tk.DISABLED)

    def _on_run(self) -> None:
        tipos = self._get_selected_types()
        if not tipos:
            messagebox.showerror("Validação", "Selecione pelo menos um tipo de massa.")
            return

        # Quantidade por tipo apenas para 1 e 3 (o tipo 2 é controlado pelos campos abaixo)
        qtd_13 = 0
        if any(t in {"1", "3"} for t in tipos):
            try:
                qtd_13 = int(self._var_qtd_por_tipo.get().strip())
                if qtd_13 <= 0:
                    raise ValueError
            except Exception:
                messagebox.showerror(
                    "Validação",
                    "Quantidade por tipo (tipos 1 e 3) deve ser um número inteiro maior que 0.",
                )
                return

        invalid_breakdown = None
        qtd_2_total = 0
        if "2" in tipos:
            invalid_breakdown = {}
            for label, var in self._invalid_vars.items():
                try:
                    n = int(var.get().strip() or "0")
                    if n < 0:
                        raise ValueError
                except Exception:
                    messagebox.showerror("Validação", f"Valor inválido para '{label}'. Use inteiro >= 0.")
                    return
                invalid_breakdown[label] = n
                qtd_2_total += n

            if qtd_2_total <= 0:
                messagebox.showerror(
                    "Validação",
                    "Você selecionou o tipo 2 (inválidos), mas o total por tipo de erro está 0. Informe pelo menos 1 item.",
                )
                return

            ok = messagebox.askyesno(
                "Confirmar",
                f"Total solicitado de inválidos (tipo 2) = {qtd_2_total} itens. Confirmar?",
            )
            if not ok:
                return

        formatado = self._var_formatado.get()
        output_format = (self._var_output_format.get() or "txt").strip().lower()
        if output_format not in {"txt", "json", "csv"}:
            messagebox.showerror("Validação", "Formato de saída inválido. Use TXT, JSON ou CSV.")
            return

        quantidades_por_tipo: dict[str, int] = {}
        for t in tipos:
            if t == "2":
                quantidades_por_tipo[t] = int(qtd_2_total)
            else:
                quantidades_por_tipo[t] = int(qtd_13)

        self._set_busy(True)
        self._btn_open.configure(state=tk.DISABLED)
        self._last_output_path = None

        self._append_log(
            f"Iniciando: tipos={', '.join(tipos)} | qtd_1_3={qtd_13} | invalidos_total={qtd_2_total} | formato={output_format.upper()} | formatado={'Sim' if formatado else 'Não'}"
        )

        thread = threading.Thread(
            target=self._worker_generate,
            args=(tipos, formatado, qtd_13, quantidades_por_tipo, invalid_breakdown, output_format),
            daemon=True,
        )
        thread.start()

    def _worker_generate(
        self,
        tipos: list[str],
        formatado: bool,
        qtd_por_tipo: int,
        quantidades_por_tipo: dict[str, int],
        invalid_breakdown: dict[str, int] | None,
        output_format: str,
    ) -> None:
        try:
            prompt = gerar_prompt(
                tipos,
                formatado,
                qtd_por_tipo,
                quantidades_por_tipo=quantidades_por_tipo,
                invalid_breakdown=invalid_breakdown,
            )
            dados = gerar_massa(prompt)
            if not dados:
                raise RuntimeError("Falha ao gerar massa (sem dados retornados).")

            if output_format == "json":
                output_path = salvar_json(
                    dados,
                    qtd_por_tipo,
                    tipos,
                    formatado,
                    quantidades_por_tipo=quantidades_por_tipo,
                    invalid_breakdown=invalid_breakdown,
                )
            elif output_format == "csv":
                output_path = salvar_csv(
                    dados,
                    qtd_por_tipo,
                    tipos,
                    formatado,
                    quantidades_por_tipo=quantidades_por_tipo,
                    invalid_breakdown=invalid_breakdown,
                )
            else:
                output_path = salvar_txt(
                    dados,
                    qtd_por_tipo,
                    tipos,
                    formatado,
                    quantidades_por_tipo=quantidades_por_tipo,
                    invalid_breakdown=invalid_breakdown,
                )

            self.after(0, self._on_success, output_path)
        except Exception as e:
            self.after(0, self._on_error, str(e))

    def _on_success(self, output_path: str) -> None:
        self._last_output_path = output_path
        self._append_log(f"OK: arquivo gerado em: {output_path}")
        self._btn_open.configure(state=tk.NORMAL)
        self._set_busy(False)

    def _on_error(self, message: str) -> None:
        self._append_log(f"ERRO: {message}")
        self._set_busy(False)
        messagebox.showerror("Erro", message)

    def _on_open_output(self) -> None:
        if not self._last_output_path:
            return
        try:
            import os

            os.startfile(self._last_output_path)  # type: ignore[attr-defined]
        except Exception as e:
            messagebox.showerror("Erro", f"Não foi possível abrir o arquivo: {e}")


def main() -> None:
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
