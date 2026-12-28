import json
import calendar
from datetime import date, datetime, timedelta
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox

# Valores de planejamento a partir do transplante para o canteiro.
CATALOGO = {
    "Cebolinha": {"dias": 60, "adubacao": [15, 30, 45],
                  "nota": "Primeiro corte estimado. A cebolinha pode rebrotar."},
    "Alface": {"dias": 35, "adubacao": [15, 30],
               "nota": "Estimativa para alface crespa plantada como muda no canteiro."},
    "Repolho": {"dias": 75, "adubacao": [30, 60],
                "nota": "Estimativa para repolho plantado como muda no canteiro."},
}

ARQUIVO = Path(__file__).resolve().with_name("plantios.json")


def ler_dados():
    if not ARQUIVO.exists():
        return []
    with ARQUIVO.open(encoding="utf-8") as arquivo:
        dados = json.load(arquivo)
    if not isinstance(dados, list):
        raise ValueError("O arquivo de dados deve conter uma lista de plantios.")
    return dados


def salvar_dados(dados):
    temporario = ARQUIVO.with_suffix(".tmp")
    with temporario.open("w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=2)
    temporario.replace(ARQUIVO)


def data_br(texto):
    return datetime.strptime(texto.strip(), "%d/%m/%Y").date()


def formatar_data(data):
    return data.strftime("%d/%m/%Y")


def criar_registro(cultura, local, plantio, dias):
    cultura, local = cultura.strip(), local.strip()
    if not cultura or not local:
        raise ValueError("Informe a cultura e o local do plantio.")
    inicio = data_br(plantio)
    ciclo = int(dias)
    if ciclo < 1 or ciclo > 3650:
        raise ValueError("Informe um ciclo entre 1 e 3650 dias.")
    previsao = inicio + timedelta(days=ciclo)
    return {"cultura": cultura, "local": local, "plantio": inicio.isoformat(),
            "dias": ciclo, "previsao": previsao.isoformat(), "colheita": None,
            "adubacao": [ (inicio + timedelta(days=d)).isoformat()
                         for d in CATALOGO.get(cultura, {}).get("adubacao", []) if d < ciclo ]}


def adicionar_acontecimento(registro, tipo, dia):
    """Retorna uma cópia com o acontecimento realizado."""
    if tipo not in ("Adubação", "Colheita"):
        raise ValueError("Tipo inválido.")
    if not date.fromisoformat(registro["plantio"]) <= dia <= date.today():
        raise ValueError("Data fora do período do cultivo.")
    data = dia.isoformat()
    eventos = [dict(e) for e in registro.get("eventos", [])]
    correspondente = None
    for evento in eventos:
        nome = evento["tipo"].lower()
        mesmo_tipo = (nome == tipo.lower() or
                      (tipo == "Colheita" and nome.startswith("corte de ")) or
                      (tipo == "Adubação" and nome == "avaliar adubação"))
        if mesmo_tipo and evento["data"] == data:
            if evento.get("situacao", "").lower() in ("realizado", "concluído", "concluido"):
                raise ValueError("Este acontecimento já está registrado nessa data.")
            correspondente = evento
    if correspondente is not None:
        correspondente.update(tipo=tipo, situacao="realizado")
    else:
        eventos.append({"tipo": tipo, "data": data, "situacao": "realizado"})
    eventos.sort(key=lambda e: e["data"])
    atualizado = dict(registro, eventos=eventos)
    if tipo == "Colheita":
        atualizado["colheita"] = data
    return atualizado


def proximas_atividades(registro):
    """Sugestões de acompanhamento, calculadas sem alterar o histórico."""
    inicio = date.fromisoformat(registro["plantio"])
    previsao = date.fromisoformat(registro["previsao"])
    eventos = registro.get("eventos", [])
    adubacoes, colheitas = [], []
    for evento in eventos:
        situacao = evento.get("situacao", "").lower()
        if situacao not in ("realizado", "concluído", "concluido"):
            continue
        tipo = evento["tipo"].lower()
        dia = date.fromisoformat(evento["data"])
        if tipo in ("adubação", "avaliar adubação"):
            adubacoes.append(dia)
        if tipo == "colheita" or tipo.startswith("corte de "):
            colheitas.append(dia)
    if registro.get("colheita"):
        colheitas.append(date.fromisoformat(registro["colheita"]))
    cultura = registro["cultura"].strip()
    perfil = CATALOGO.get(cultura, {})
    intervalos = perfil.get("adubacao", [])
    intervalo = intervalos[0] if intervalos else None
    ultima_colheita = max(colheitas) if colheitas else None
    if ultima_colheita:
        if cultura == "Cebolinha":
            futuras = [date.fromisoformat(e["data"]) for e in eventos
                       if (e["tipo"].lower() == "colheita" or e["tipo"].lower().startswith("corte de "))
                       and e.get("situacao", "").lower() in ("planejado", "previsto")
                       and date.fromisoformat(e["data"]) > ultima_colheita]
            colheita = min(futuras) if futuras else ultima_colheita + timedelta(days=25)
        else:
            colheita = None
        if cultura == "Cebolinha" and colheita:
            marco = max([ultima_colheita] + [d for d in adubacoes if d >= ultima_colheita])
            avaliar = marco + timedelta(days=intervalo or 15)
            return (avaliar if avaliar < colheita else None), colheita
        return None, colheita
    if adubacoes and intervalo:
        proxima = max(adubacoes) + timedelta(days=intervalo)
    elif intervalo:
        proxima = inicio + timedelta(days=intervalo)
    else:
        proxima = None
    if proxima and proxima >= previsao:
        proxima = None
    return proxima, previsao


def descricao_prazo(dia, hoje=None):
    if dia is None:
        return "Sem previsão"
    hoje = hoje or date.today()
    diferenca = (dia - hoje).days
    prazo = ("hoje" if diferenca == 0 else
             f"em {diferenca} dia(s)" if diferenca > 0 else
             f"há {-diferenca} dia(s), revisar")
    return f"{formatar_data(dia)}  •  {prazo}"


class Calendario(ttk.Frame):
    """Seletor de data com navegação por mês."""
    def __init__(self, pai, inicial, minimo=None, maximo=None):
        super().__init__(pai, padding=8)
        self.selecionada = inicial
        self.minimo, self.maximo = minimo, maximo
        self.ano, self.mes = inicial.year, inicial.month
        self.grade = ttk.Frame(self)
        self.grade.pack(fill="both", expand=True)
        self.rotulo = ttk.Label(self, anchor="center")
        self.rotulo.pack(fill="x", pady=4)
        self.desenhar()

    def mudar_mes(self, passo):
        numero = self.ano * 12 + self.mes - 1 + passo
        ano, mes = divmod(numero, 12)
        if 1 <= ano <= 9999:
            self.ano, self.mes = ano, mes + 1
            self.desenhar()

    def escolher(self, dia):
        self.selecionada = date(self.ano, self.mes, dia)
        self.desenhar()

    def desenhar(self):
        for widget in self.grade.winfo_children():
            widget.destroy()
        meses = ("Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
                 "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro")
        ttk.Button(self.grade, text="‹", width=3, command=lambda: self.mudar_mes(-1)).grid(row=0, column=0)
        ttk.Label(self.grade, text=f"{meses[self.mes-1]} {self.ano}", anchor="center").grid(row=0, column=1, columnspan=5, sticky="ew")
        ttk.Button(self.grade, text="›", width=3, command=lambda: self.mudar_mes(1)).grid(row=0, column=6)
        for col, nome in enumerate(("Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom")):
            ttk.Label(self.grade, text=nome, anchor="center").grid(row=1, column=col, sticky="ew")
            self.grade.columnconfigure(col, weight=1)
        for linha, semana in enumerate(calendar.monthcalendar(self.ano, self.mes), 2):
            for col, dia in enumerate(semana):
                if not dia:
                    continue
                data = date(self.ano, self.mes, dia)
                botao = ttk.Button(self.grade, text=f"[{dia}]" if data == self.selecionada else str(dia),
                                   width=4, command=lambda d=dia: self.escolher(d))
                if (self.minimo and data < self.minimo) or (self.maximo and data > self.maximo):
                    botao.state(["disabled"])
                botao.grid(row=linha, column=col, padx=1, pady=1, sticky="ew")
        self.rotulo.configure(text="Data escolhida: " + formatar_data(self.selecionada))


class Horta:
    def __init__(self, janela):
        self.janela = janela
        janela.title("Horta Comunitária")
        janela.geometry("960x720")
        janela.minsize(800, 600)
        self.selecionado = None
        try:
            self.dados = ler_dados()
        except (OSError, ValueError) as erro:
            messagebox.showerror("Erro ao ler dados", str(erro), parent=janela)
            janela.destroy()
            return

        quadro = ttk.Frame(janela, padding=14)
        quadro.pack(fill="both", expand=True)
        ttk.Label(quadro, text="Controle da Horta Comunitária",
                  font=("Segoe UI", 17, "bold")).pack(anchor="w")
        ttk.Label(quadro, text="Informe a data do plantio no canteiro.").pack(anchor="w", pady=(0, 12))
        painel = ttk.LabelFrame(quadro, text="Próximas atividades do plantio selecionado", padding=10)
        painel.pack(fill="x", pady=(0, 10))
        painel.columnconfigure(0, weight=1)
        painel.columnconfigure(1, weight=1)
        self.proxima_adubacao = ttk.Label(painel, text="Selecione um plantio", font=("Segoe UI", 13, "bold"), foreground="#24613a")
        self.proxima_colheita = ttk.Label(painel, text="Selecione um plantio", font=("Segoe UI", 13, "bold"), foreground="#245681")
        ttk.Label(painel, text="Avaliar adubação").grid(row=0, column=0, sticky="w", padx=6)
        ttk.Label(painel, text="Colheita estimada").grid(row=0, column=1, sticky="w", padx=6)
        self.proxima_adubacao.grid(row=1, column=0, sticky="w", padx=6, pady=4)
        self.proxima_colheita.grid(row=1, column=1, sticky="w", padx=6, pady=4)
        self.nome_painel = ttk.Label(painel, text="Selecione uma linha na tabela para consultar.")
        self.nome_painel.grid(row=2, column=0, columnspan=2, sticky="w", padx=6)
        formulario = ttk.LabelFrame(quadro, text="Dados do plantio", padding=10)
        formulario.pack(fill="x")
        self.campos = {}
        for coluna, (chave, rotulo, inicial) in enumerate([
            ("cultura", "Cultura", "Cebolinha"), ("local", "Local / canteiro", ""),
            ("plantio", "Data do plantio (dd/mm/aaaa)", formatar_data(date.today())),
            ("dias", "Ciclo (dias)", "60")]):
            ttk.Label(formulario, text=rotulo).grid(row=0, column=coluna, sticky="w", padx=4)
            if chave == "cultura":
                campo = ttk.Combobox(formulario, values=list(CATALOGO), width=18)
                campo.bind("<<ComboboxSelected>>", self.aplicar_cultura)
            else:
                campo = ttk.Entry(formulario, width=14 if coluna == 3 else 22)
            campo.insert(0, inicial)
            campo.grid(row=1, column=coluna, sticky="ew", padx=4, pady=4)
            formulario.columnconfigure(coluna, weight=1)
            self.campos[chave] = campo
        self.aviso = ttk.Label(formulario, text="", wraplength=760)
        self.aviso.grid(row=2, column=0, columnspan=4, sticky="w", padx=4, pady=5)
        for chave in ("plantio", "dias"):
            self.campos[chave].bind("<KeyRelease>", lambda evento: self.previa())
        botoes = ttk.Frame(formulario)
        botoes.grid(row=3, column=0, columnspan=4, sticky="w", pady=5)
        self.salvar_botao = ttk.Button(botoes, text="Cadastrar plantio", command=self.salvar)
        self.salvar_botao.pack(side="left", padx=4)
        ttk.Button(botoes, text="Limpar", command=self.limpar).pack(side="left")

        ttk.Label(quadro, text="Plantios cadastrados").pack(anchor="w", pady=(14, 4))
        tabela_frame = ttk.Frame(quadro)
        tabela_frame.pack(fill="both", expand=True)
        colunas = ("cultura", "local", "plantio", "previsao", "status")
        self.tabela = ttk.Treeview(tabela_frame, columns=colunas, show="headings", selectmode="browse")
        for chave, titulo, largura in zip(colunas, ["Cultura", "Local", "Plantio", "Previsão", "Situação"], [140, 160, 100, 100, 110]):
            self.tabela.heading(chave, text=titulo)
            self.tabela.column(chave, width=largura, minwidth=70)
        barra = ttk.Scrollbar(tabela_frame, orient="vertical", command=self.tabela.yview)
        self.tabela.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        self.tabela.pack(side="left", fill="both", expand=True)
        acoes = ttk.Frame(quadro)
        acoes.pack(fill="x", pady=10)
        for titulo, comando in [("Editar", self.editar), ("Registrar acontecimento", self.registrar_acontecimento), ("Excluir", self.excluir)]:
            ttk.Button(acoes, text=titulo, command=comando).pack(side="left", padx=(0, 6))
        historico = ttk.LabelFrame(quadro, text="Histórico e previsões", padding=4)
        historico.pack(fill="x", pady=(0, 6))
        self.detalhe = tk.Text(historico, height=4, wrap="word", state="disabled", relief="flat")
        barra_historico = ttk.Scrollbar(historico, orient="vertical", command=self.detalhe.yview)
        self.detalhe.configure(yscrollcommand=barra_historico.set)
        barra_historico.pack(side="right", fill="y")
        self.detalhe.pack(side="left", fill="x", expand=True)
        self.tabela.bind("<<TreeviewSelect>>", lambda evento: self.detalhar())
        self.previa()
        self.resumo = ttk.Label(quadro)
        self.resumo.pack(anchor="w")
        self.atualizar()
        if self.dados:
            self.tabela.selection_set("0")
            self.detalhar()

    def aplicar_cultura(self, evento=None):
        perfil = CATALOGO.get(self.campos["cultura"].get())
        if perfil:
            self.campos["dias"].delete(0, tk.END)
            self.campos["dias"].insert(0, str(perfil["dias"]))
        self.previa()

    def previa(self):
        try:
            cultura = self.campos["cultura"].get()
            perfil = CATALOGO.get(cultura, {})
            inicio = data_br(self.campos["plantio"].get())
            dias = int(self.campos["dias"].get())
            if not 1 <= dias <= 3650:
                raise ValueError()
            colheita = formatar_data(inicio + timedelta(days=dias))
            datas = [formatar_data(inicio + timedelta(days=d))
                     for d in perfil.get("adubacao", []) if d < dias]
            texto = f"Colheita estimada: {colheita}."
            if datas:
                texto += " Avaliar adubação em: " + ", ".join(datas) + "."
            if perfil:
                texto += " " + perfil["nota"]
            self.aviso.configure(text=texto)
        except (ValueError, OverflowError):
            self.aviso.configure(text="Informe uma data válida e um ciclo em dias.")

    def mostrar_detalhe(self, texto):
        self.detalhe.configure(state="normal")
        self.detalhe.delete("1.0", "end")
        self.detalhe.insert("1.0", texto)
        self.detalhe.configure(state="disabled")

    def atualizar_painel(self, registro=None):
        if registro is None:
            self.proxima_adubacao.configure(text="Selecione um plantio")
            self.proxima_colheita.configure(text="Selecione um plantio")
            self.nome_painel.configure(text="Selecione uma linha na tabela para consultar.")
            return
        adubacao, colheita = proximas_atividades(registro)
        self.proxima_adubacao.configure(text=descricao_prazo(adubacao) if adubacao else "Reavaliar manejo")
        self.proxima_colheita.configure(text=descricao_prazo(colheita) if colheita else "Ciclo encerrado")
        self.nome_painel.configure(text=f'{registro["cultura"]} · {registro["local"]} — datas estimadas; confira o solo e o desenvolvimento.')

    def detalhar(self):
        selecao = self.tabela.selection()
        if not selecao:
            self.mostrar_detalhe("")
            self.atualizar_painel()
            return
        registro = self.dados[int(selecao[0])]
        self.atualizar_painel(registro)
        if registro.get("eventos"):
            linhas = ["Calendário do plantio"]
            for evento in registro.get("eventos", []):
                dia = formatar_data(date.fromisoformat(evento["data"]))
                linhas.append(f'{dia} — {evento["tipo"]} ({evento["situacao"]})')
            self.mostrar_detalhe("\n".join(linhas))
            return
        datas = [formatar_data(date.fromisoformat(d)) for d in registro.get("adubacao", [])]
        self.mostrar_detalhe("Avaliar adubação em: " + ", ".join(datas)
                             if datas else "Sem calendário de adubação neste registro.")

    def atualizar(self):
        for item in self.tabela.get_children():
            self.tabela.delete(item)
        for indice, registro in enumerate(self.dados):
            situacao = ("Demonstração" if registro.get("demonstracao") else
                        "Colhido" if registro.get("colheita") else "Em cultivo")
            self.tabela.insert("", "end", iid=str(indice), values=(
                registro["cultura"], registro["local"],
                formatar_data(date.fromisoformat(registro["plantio"])),
                formatar_data(date.fromisoformat(registro["previsao"])), situacao))
        self.resumo.configure(text=f"Total: {len(self.dados)} plantio(s). A previsão é estimada pelo ciclo informado.")

    def gravar(self, novos):
        selecao = self.tabela.selection()
        try:
            salvar_dados(novos)
        except OSError as erro:
            messagebox.showerror("Erro ao salvar", str(erro))
            return False
        self.dados = novos
        self.atualizar()
        if selecao and int(selecao[0]) < len(self.dados):
            self.tabela.selection_set(selecao[0])
        elif self.dados:
            self.tabela.selection_set("0")
        self.detalhar()
        return True

    def limpar(self):
        self.selecionado = None
        for chave, campo in self.campos.items():
            campo.delete(0, tk.END)
            if chave == "plantio":
                campo.insert(0, formatar_data(date.today()))
            elif chave == "cultura":
                campo.insert(0, "Cebolinha")
            elif chave == "dias":
                campo.insert(0, "60")
        self.previa()
        self.salvar_botao.configure(text="Cadastrar plantio")

    def indice(self):
        selecao = self.tabela.selection()
        if not selecao:
            messagebox.showinfo("Seleção", "Selecione um plantio na tabela.")
            return None
        return int(selecao[0])

    def bloquear_demonstracao(self, indice):
        if self.dados[indice].get("demonstracao"):
            messagebox.showinfo("Demonstração", "Este registro é simulado. Cadastre um novo plantio para dados reais.")
            return True
        return False

    def salvar(self):
        try:
            registro = criar_registro(**{chave: campo.get() for chave, campo in self.campos.items()})
            if self.selecionado is not None:
                anterior = self.dados[self.selecionado]
                for chave in ("eventos", "observacao", "adubacoes_realizadas", "colheitas_realizadas"):
                    if chave in anterior:
                        registro[chave] = anterior[chave]
                registro["colheita"] = anterior.get("colheita")
                if registro["colheita"] and registro["colheita"] < registro["plantio"]:
                    raise ValueError("O plantio não pode ocorrer depois da colheita.")
        except (ValueError, OverflowError):
            messagebox.showwarning("Dados inválidos", "Confira cultura, local, data (dd/mm/aaaa) e ciclo em dias.")
            return
        novos = self.dados.copy()
        if self.selecionado is None:
            novos.append(registro)
        else:
            novos[self.selecionado] = registro
        if self.gravar(novos):
            self.limpar()

    def editar(self):
        indice = self.indice()
        if indice is None:
            return
        if self.bloquear_demonstracao(indice):
            return
        registro = self.dados[indice]
        self.selecionado = indice
        valores = {"cultura": registro["cultura"], "local": registro["local"],
                   "plantio": formatar_data(date.fromisoformat(registro["plantio"])), "dias": str(registro["dias"])}
        for chave, valor in valores.items():
            self.campos[chave].delete(0, tk.END)
            self.campos[chave].insert(0, valor)
        self.previa()
        self.salvar_botao.configure(text="Salvar alteração")

    def registrar_acontecimento(self):
        indice = self.indice()
        if indice is None:
            return
        if self.bloquear_demonstracao(indice):
            return
        registro = self.dados[indice]
        inicio = date.fromisoformat(registro["plantio"])
        hoje = date.today()
        if inicio > hoje:
            messagebox.showwarning("Data do plantio", "Ainda não é possível registrar acontecimentos realizados antes do plantio.")
            return
        janela = tk.Toplevel(self.janela)
        janela.title("Registrar acontecimento")
        janela.transient(self.janela)
        corpo = ttk.Frame(janela, padding=12)
        corpo.pack(fill="both", expand=True)
        ttk.Label(corpo, text=f'{registro["cultura"]} • {registro["local"]}').pack(anchor="w")
        ttk.Label(corpo, text="Tipo de acontecimento").pack(anchor="w", pady=(10, 2))
        tipo = ttk.Combobox(corpo, values=("Adubação", "Colheita"), state="readonly")
        tipo.current(0)
        tipo.pack(fill="x")
        calendario = Calendario(corpo, hoje, minimo=inicio, maximo=hoje)
        calendario.pack(fill="both", expand=True, pady=8)

        def salvar_evento():
            dia = calendario.selecionada
            if not inicio <= dia <= hoje:
                messagebox.showwarning("Data inválida", "Escolha uma data entre o plantio e hoje.", parent=janela)
                return
            try:
                atualizado = adicionar_acontecimento(registro, tipo.get(), dia)
            except ValueError as erro:
                messagebox.showinfo("Acontecimento", str(erro), parent=janela)
                return
            novos = self.dados.copy()
            novos[indice] = atualizado
            if self.gravar(novos):
                janela.destroy()
                self.tabela.selection_set(str(indice))
                self.detalhar()
                messagebox.showinfo("Acontecimento", "Registro salvo.", parent=self.janela)

        botoes = ttk.Frame(corpo)
        botoes.pack(fill="x", pady=4)
        ttk.Button(botoes, text="Salvar acontecimento", command=salvar_evento).pack(side="left", padx=4)
        ttk.Button(botoes, text="Cancelar", command=janela.destroy).pack(side="left", padx=4)
        janela.grab_set()

    def excluir(self):
        indice = self.indice()
        if indice is None:
            return
        if messagebox.askyesno("Excluir", "Deseja excluir este plantio?"):
            novos = self.dados.copy()
            novos.pop(indice)
            if self.gravar(novos):
                self.limpar()


if __name__ == "__main__":
    janela = tk.Tk()
    Horta(janela)
    janela.mainloop()



