
import os
import threading
import time
import serial
import requests
import customtkinter as ctk
from tkinter import messagebox

# ==========================================
# CONFIGURACOES
# ==========================================

PORTA_ARDUINO = "COM3"
BAUD_RATE = 9600

API_URL_AUTH = "http://localhost:3000/api/arduino/auth"
API_URL_ENTREGA = "http://localhost:3000/api/entrega"
API_URL_DEVOLUCAO = "http://localhost:3000/api/devolucao"

ARMARIO = 1
COMPARTIMENTO = "A1"
ID_EPI = 1
QUANTIDADE = 1

ARDUINO_KEY = os.environ.get("ARDUINO_SECRET", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4gRG9lIiwiYWRtaW4iOnRydWUsImlhdCI6MTUxNjIzOTAyMn0.KMUFsIDTnFmyG3nMiGM6H9FNFUROf3wh7SmqJp-QV30")
HEADERS = {"X-Arduino-Key": ARDUINO_KEY}

OBSERVACAO_RETIRADA = "Retirada via armario Arduino"
OBSERVACAO_DEVOLUCAO = "Devolucao via armario Arduino"

# ==========================================
# CORES E APARENCIA
# ==========================================

ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")

BG = "#F3F5F9"
NAVY = "#172B4D"
YELLOW = "#F9C539"
WHITE = "#FFFFFF"
GREEN = "#16A36A"
RED = "#DC4545"
GRAY = "#718096"


# ==========================================
# COMUNICACAO COM ARDUINO
# ==========================================

arduino = None
arduino_lock = threading.Lock()


def conectar_arduino():
    global arduino

    try:
        arduino = serial.Serial(
            PORTA_ARDUINO,
            BAUD_RATE,
            timeout=1,
            write_timeout=2
        )
        time.sleep(2)
        return True

    except (serial.SerialException, OSError) as erro:
        print("Erro Arduino:", erro)
        arduino = None
        return False


def arduino_write(dados):
    with arduino_lock:
        if arduino and arduino.is_open:
            try:
                arduino.write(dados)
                arduino.flush()
            except serial.SerialException:
                print("Falha na comunicacao com Arduino.")


# ==========================================
# COMUNICACAO COM API
# ==========================================

def requisitar(metodo, url, payload=None):

    try:
        if metodo == "GET":
            resposta = requests.get(
                url,
                headers=HEADERS,
                timeout=10
            )
        else:
            resposta = requests.post(
                url,
                json=payload,
                headers=HEADERS,
                timeout=10
            )

        try:
            resultado = resposta.json()
        except ValueError:
            resultado = {}

        return resposta, resultado

    except requests.exceptions.RequestException as erro:
        return None, {"error": str(erro)}


# ==========================================
# INTERFACE
# ==========================================

class ProtecTI(ctk.CTk):

    def __init__(self):
        super().__init__()

        self.title("ProtecTI | Armario Inteligente")
        self.geometry("1050x720")
        self.minsize(900, 650)
        self.configure(fg_color=BG)

        self.operacao = ctk.StringVar(value="Retirar EPI")
        self.funcionario_id = None
        self.matricula_atual = None
        self.entregas_pendentes = []

        self.arduino_conectado = False
        self.processando = False

        self.criar_interface()

        threading.Thread(
            target=self.iniciar_arduino,
            daemon=True
        ).start()

        self.protocol("WM_DELETE_WINDOW", self.fechar)

    # ======================================
    # ESTRUTURA PRINCIPAL
    # ======================================

    def criar_interface(self):

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # MENU LATERAL

        self.sidebar = ctk.CTkFrame(
            self,
            width=235,
            corner_radius=0,
            fg_color=NAVY
        )

        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)

        logo = ctk.CTkFrame(
            self.sidebar,
            fg_color="transparent"
        )
        logo.pack(fill="x", padx=22, pady=(35, 45))

        ctk.CTkLabel(
            logo,
            text="🛡",
            font=("Arial", 35),
            text_color=YELLOW
        ).pack(anchor="w")

        ctk.CTkLabel(
            logo,
            text="ProtecTI",
            font=("Arial", 27, "bold"),
            text_color=WHITE
        ).pack(anchor="w")

        ctk.CTkLabel(
            logo,
            text="GESTAO INTELIGENTE DE EPIs",
            font=("Arial", 9, "bold"),
            text_color="#B7C5D8"
        ).pack(anchor="w", pady=(3, 0))

        ctk.CTkLabel(
            self.sidebar,
            text="MENU PRINCIPAL",
            font=("Arial", 10, "bold"),
            text_color="#9BAEC8"
        ).pack(anchor="w", padx=22, pady=(0, 15))

        self.menu_button(
            "📦  Operações",
            self.mostrar_operacoes
        )

        self.menu_button(
            "🔌  Dispositivos",
            self.mostrar_dispositivos
        )

        # STATUS LATERAL

        self.sidebar_status = ctk.CTkFrame(
            self.sidebar,
            fg_color="#263D60",
            corner_radius=12
        )
        self.sidebar_status.pack(
            side="bottom",
            fill="x",
            padx=15,
            pady=20
        )

        ctk.CTkLabel(
            self.sidebar_status,
            text="STATUS DO SISTEMA",
            font=("Arial", 10, "bold"),
            text_color="#B7C5D8"
        ).pack(anchor="w", padx=12, pady=(12, 8))

        self.label_arduino = ctk.CTkLabel(
            self.sidebar_status,
            text="● Arduino: Conectando",
            font=("Arial", 11),
            text_color=YELLOW
        )
        self.label_arduino.pack(anchor="w", padx=12, pady=4)

        self.label_api = ctk.CTkLabel(
            self.sidebar_status,
            text="● API: Aguardando",
            font=("Arial", 11),
            text_color=YELLOW
        )
        self.label_api.pack(anchor="w", padx=12, pady=(4, 12))

        # CONTEUDO PRINCIPAL

        self.conteudo = ctk.CTkFrame(
            self,
            fg_color=BG,
            corner_radius=0
        )

        self.conteudo.grid(
            row=0,
            column=1,
            sticky="nsew",
            padx=35,
            pady=30
        )

        self.conteudo.grid_columnconfigure(0, weight=1)

        self.criar_pagina_operacoes()

    def menu_button(self, texto, comando):

        ctk.CTkButton(
            self.sidebar,
            text=texto,
            command=comando,
            anchor="w",
            height=45,
            corner_radius=8,
            fg_color="transparent",
            hover_color="#263D60",
            text_color=WHITE,
            font=("Arial", 13)
        ).pack(fill="x", padx=12, pady=3)

    # ======================================
    # PAGINA DE OPERACOES
    # ======================================

    def limpar_conteudo(self):

        for widget in self.conteudo.winfo_children():
            widget.destroy()

    def criar_pagina_operacoes(self):

        self.limpar_conteudo()

        ctk.CTkLabel(
            self.conteudo,
            text="Armario inteligente",
            font=("Arial", 28, "bold"),
            text_color=NAVY
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkLabel(
            self.conteudo,
            text="Gerencie a retirada e devolucao de equipamentos.",
            font=("Arial", 13),
            text_color=GRAY
        ).grid(row=1, column=0, sticky="w", pady=(5, 25))

        # CARD PRINCIPAL

        card = ctk.CTkFrame(
            self.conteudo,
            fg_color=WHITE,
            corner_radius=16
        )

        card.grid(
            row=2,
            column=0,
            sticky="ew"
        )

        card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            card,
            text="Selecione uma operacao",
            font=("Arial", 17, "bold"),
            text_color=NAVY
        ).pack(anchor="w", padx=25, pady=(25, 12))

        self.seletor = ctk.CTkSegmentedButton(
            card,
            values=["Retirar EPI", "Devolver EPI"],
            variable=self.operacao,
            command=self.alterar_operacao,
            height=42,
            selected_color=NAVY,
            selected_hover_color="#263D60"
        )

        self.seletor.pack(fill="x", padx=25, pady=(0, 25))

        ctk.CTkFrame(
            card,
            height=1,
            fg_color="#E5EAF1"
        ).pack(fill="x", padx=25)

        ctk.CTkLabel(
            card,
            text="Identificacao do funcionario",
            font=("Arial", 17, "bold"),
            text_color=NAVY
        ).pack(anchor="w", padx=25, pady=(25, 15))

        self.campo_matricula = ctk.CTkEntry(
            card,
            placeholder_text="Digite a matricula",
            height=45,
            corner_radius=8,
            border_color="#DCE2EA",
            font=("Arial", 13)
        )

        self.campo_matricula.pack(fill="x", padx=25, pady=6)

        self.campo_senha = ctk.CTkEntry(
            card,
            placeholder_text="Digite a senha do armario",
            show="*",
            height=45,
            corner_radius=8,
            border_color="#DCE2EA",
            font=("Arial", 13)
        )

        self.campo_senha.pack(fill="x", padx=25, pady=6)

        # AREA DE DEVOLUCAO

        self.area_devolucao = ctk.CTkFrame(
            card,
            fg_color="transparent"
        )

        self.label_entrega = ctk.CTkLabel(
            self.area_devolucao,
            text="Selecione a entrega:",
            font=("Arial", 12, "bold"),
            text_color=NAVY
        )
        self.label_entrega.pack(anchor="w", pady=(10, 5))

        self.seletor_entrega = ctk.CTkComboBox(
            self.area_devolucao,
            values=["Nenhuma entrega carregada"],
            height=42,
            state="readonly"
        )
        self.seletor_entrega.pack(fill="x")

        # BOTAO PRINCIPAL

        self.botao = ctk.CTkButton(
            card,
            text="AUTENTICAR E RETIRAR",
            command=self.autenticar,
            height=48,
            corner_radius=8,
            fg_color=YELLOW,
            hover_color="#E8B426",
            text_color=NAVY,
            font=("Arial", 13, "bold")
        )

        self.botao.pack(fill="x", padx=25, pady=25)

        # RESULTADO

        self.status_label = ctk.CTkLabel(
            self.conteudo,
            text="Aguardando identificacao do funcionario.",
            font=("Arial", 12),
            text_color=GRAY
        )

        self.status_label.grid(
            row=3,
            column=0,
            sticky="w",
            pady=20
        )

        self.alterar_operacao(self.operacao.get())

    # ======================================
    # ALTERAR OPERACAO
    # ======================================

    def alterar_operacao(self, valor):

        self.area_devolucao.pack_forget()

        self.botao.configure(
            text="AUTENTICAR E RETIRAR"
            if valor == "Retirar EPI"
            else "AUTENTICAR E BUSCAR DEVOLUCOES"
        )

        self.status_label.configure(
            text="Aguardando identificacao do funcionario.",
            text_color=GRAY
        )

        if valor == "Devolver EPI":
            self.area_devolucao.pack(
                fill="x",
                padx=25,
                pady=5
            )

    # ======================================
    # AUTENTICACAO
    # ======================================

    def autenticar(self):

        if self.processando:
            return

        matricula = self.campo_matricula.get().strip()
        senha = self.campo_senha.get()

        if not matricula or not senha:
            messagebox.showwarning(
                "Atencao",
                "Preencha a matricula e a senha."
            )
            return

        if not self.arduino_conectado:
            messagebox.showerror(
                "Arduino desconectado",
                "Nao foi possivel conectar ao Arduino."
            )
            return

        self.matricula_atual = matricula

        self.executar_async(
            self.processo_autenticacao,
            matricula,
            senha
        )

    def processo_autenticacao(self, matricula, senha):

        resposta, resultado = requisitar(
            "POST",
            API_URL_AUTH,
            {
                "matricula": matricula,
                "senha": senha,
                "armario": ARMARIO,
                "compartimento": COMPARTIMENTO
            }
        )

        if resposta is None:
            self.after(
                0,
                lambda: self.finalizar_erro(
                    "Nao foi possivel conectar a API."
                )
            )
            return

        if not resposta.ok or not resultado.get("autorizado"):

            arduino_write(b"NEGADO\n")

            erro = resultado.get(
                "error",
                "Acesso negado pelo ProtecTI."
            )

            self.after(
                0,
                lambda: self.finalizar_erro(erro)
            )
            return

        self.funcionario_id = resultado.get("id_func")

        if self.operacao.get() == "Retirar EPI":
            self.processo_retirada()

        else:
            self.buscar_devolucoes()

    # ======================================
    # RETIRADA
    # ======================================

    def processo_retirada(self):

        resposta, resultado = requisitar(
            "POST",
            API_URL_ENTREGA,
            {
                "id_func": self.funcionario_id,
                "id_epi": ID_EPI,
                "quantidade": QUANTIDADE,
                "observacao": OBSERVACAO_RETIRADA
            }
        )

        if resposta is None:
            self.after(
                0,
                lambda: self.finalizar_erro(
                    "Erro de comunicacao com a API."
                )
            )
            return

        if resposta.ok:

            arduino_write(b"LIBERADO\n")

            self.after(
                0,
                lambda: self.finalizar_sucesso(
                    "Retirada registrada com sucesso!"
                )
            )

        else:

            arduino_write(b"NEGADO\n")

            erro = resultado.get(
                "error",
                "Nao foi possivel registrar a retirada."
            )

            self.after(
                0,
                lambda: self.finalizar_erro(erro)
            )

    # ======================================
    # DEVOLUCAO
    # ======================================

    def buscar_devolucoes(self):

        resposta, resultado = requisitar(
            "GET",
            API_URL_DEVOLUCAO
        )

        if resposta is None or not resposta.ok:

            self.after(
                0,
                lambda: self.finalizar_erro(
                    "Erro ao buscar entregas pendentes."
                )
            )
            return

        pendentes = [
            p for p in (resultado.get("pendentes") or [])
            if str(p.get("matricula")) == str(self.matricula_atual)
        ]

        self.after(
            0,
            lambda: self.exibir_devolucoes(pendentes)
        )

    def exibir_devolucoes(self, pendentes):

        self.entregas_pendentes = pendentes

        if not pendentes:

            arduino_write(b"NEGADO\n")

            self.finalizar_erro(
                "Nenhuma entrega pendente para devolucao."
            )
            return

        opcoes = []

        for p in pendentes:

            texto = (
                f"{p.get('epi')} | "
                f"Entrega #{p.get('id_entrega')} | "
                f"Qtd: {p.get('qtdEntregue')}"
            )

            opcoes.append(texto)

        self.seletor_entrega.configure(values=opcoes)
        self.seletor_entrega.set(opcoes[0])

        self.botao.configure(
            text="CONFIRMAR DEVOLUCAO",
            command=self.confirmar_devolucao,
            state="normal",
            fg_color=GREEN,
            hover_color="#128052"
        )

        self.status_label.configure(
            text="Funcionario autenticado. Selecione a entrega.",
            text_color=GREEN
        )

        self.processando = False

    def confirmar_devolucao(self):

        if self.processando:
            return

        escolha = self.seletor_entrega.get()

        opcoes = [
            f"{p.get('epi')} | "
            f"Entrega #{p.get('id_entrega')} | "
            f"Qtd: {p.get('qtdEntregue')}"
            for p in self.entregas_pendentes
        ]

        if escolha not in opcoes:
            messagebox.showwarning(
                "Atencao",
                "Selecione uma entrega valida."
            )
            return

        indice = opcoes.index(escolha)
        entrega = self.entregas_pendentes[indice]

        self.executar_async(
            self.processo_devolucao,
            entrega.get("id_entrega")
        )

    def processo_devolucao(self, id_entrega):

        resposta, resultado = requisitar(
            "POST",
            API_URL_DEVOLUCAO,
            {
                "id_entrega": id_entrega,
                "id_func": self.funcionario_id,
                "quantidade": QUANTIDADE,
                "estado": "bom",
                "observacao": OBSERVACAO_DEVOLUCAO
            }
        )

        if resposta is None:
            self.after(
                0,
                lambda: self.finalizar_erro(
                    "Erro de comunicacao com a API."
                )
            )
            return

        if resposta.ok:

            arduino_write(b"LIBERADO\n")

            self.after(
                0,
                lambda: self.finalizar_sucesso(
                    "Devolucao registrada com sucesso!"
                )
            )

        else:

            arduino_write(b"NEGADO\n")

            erro = resultado.get(
                "error",
                "Nao foi possivel registrar a devolucao."
            )

            self.after(
                0,
                lambda: self.finalizar_erro(erro)
            )

    # ======================================
    # CONTROLE DA INTERFACE
    # ======================================

    def executar_async(self, funcao, *args):

        if self.processando:
            return

        self.processando = True

        self.botao.configure(
            state="disabled",
            text="PROCESSANDO..."
        )

        self.status_label.configure(
            text="Aguarde, processando solicitacao...",
            text_color=GRAY
        )

        threading.Thread(
            target=funcao,
            args=args,
            daemon=True
        ).start()

    def finalizar_sucesso(self, mensagem):
        self.processando = False

        self.botao.configure(
            state="normal",
            text="AUTENTICAR E RETIRAR"
            if self.operacao.get() == "Retirar EPI"
            else "AUTENTICAR E BUSCAR DEVOLUCOES",
            command=self.autenticar,
            fg_color=YELLOW,
            hover_color="#E8B426",
            text_color=NAVY
        )

        self.status_label.configure(
            text="✔ " + mensagem,
            text_color=GREEN
        )

        self.campo_matricula.delete(0, "end")
        self.campo_senha.delete(0, "end")

        # Resetar seletor de devoluções
        if self.operacao.get() == "Devolver EPI":

            self.entregas_pendentes = []

            self.seletor_entrega.configure(
                values=["Nenhuma entrega carregada"]
            )

            self.seletor_entrega.set("Nenhuma entrega carregada")

        messagebox.showinfo(
            "Operacao concluida",
            mensagem
        )
    
    def finalizar_erro(self, mensagem):

        self.processando = False

        self.botao.configure(state="normal")

        self.status_label.configure(
            text="✖ " + mensagem,
            text_color=RED
        )

        messagebox.showerror(
            "Erro na operacao",
            str(mensagem)
        )

        self.botao.configure(
            text="AUTENTICAR E RETIRAR"
            if self.operacao.get() == "Retirar EPI"
            else "AUTENTICAR E BUSCAR DEVOLUCOES",
            command=self.autenticar
        )

    # ======================================
    # DISPOSITIVOS
    # ======================================

    def iniciar_arduino(self):

        conectado = conectar_arduino()

        self.arduino_conectado = conectado

        if conectado:
            self.after(
                0,
                lambda: self.label_arduino.configure(
                    text="● Arduino: Conectado",
                    text_color="#42D69B"
                )
            )
        else:
            self.after(
                0,
                lambda: self.label_arduino.configure(
                    text="● Arduino: Desconectado",
                    text_color="#FF7777"
                )
            )

    def mostrar_dispositivos(self):

        self.limpar_conteudo()

        ctk.CTkLabel(
            self.conteudo,
            text="Dispositivos",
            font=("Arial", 28, "bold"),
            text_color=NAVY
        ).pack(anchor="w", pady=(0, 25))

        card = ctk.CTkFrame(
            self.conteudo,
            fg_color=WHITE,
            corner_radius=15
        )
        card.pack(fill="x")

        ctk.CTkLabel(
            card,
            text="Arduino Mega",
            font=("Arial", 19, "bold"),
            text_color=NAVY
        ).pack(anchor="w", padx=25, pady=(25, 10))

        ctk.CTkLabel(
            card,
            text=f"Porta serial: {PORTA_ARDUINO}",
            text_color=GRAY
        ).pack(anchor="w", padx=25, pady=5)

        ctk.CTkLabel(
            card,
            text=f"Velocidade: {BAUD_RATE} baud",
            text_color=GRAY
        ).pack(anchor="w", padx=25, pady=5)

        self.label_dispositivo = ctk.CTkLabel(
            card,
            text=(
                "Conectado"
                if self.arduino_conectado
                else "Desconectado"
            ),
            font=("Arial", 14, "bold"),
            text_color=GREEN if self.arduino_conectado else RED
        )

        self.label_dispositivo.pack(
            anchor="w",
            padx=25,
            pady=15
        )

        ctk.CTkButton(
            card,
            text="Testar conexao",
            command=self.testar_arduino,
            fg_color=NAVY,
            height=42
        ).pack(
            anchor="w",
            padx=25,
            pady=(0, 25)
        )

    def testar_arduino(self):

        if self.arduino_conectado:
            messagebox.showinfo(
                "Arduino",
                "Arduino conectado corretamente!"
            )
        else:
            messagebox.showerror(
                "Arduino",
                "Arduino nao conectado. Verifique a porta COM."
            )

    def mostrar_operacoes(self):
        self.criar_pagina_operacoes()

    # ======================================
    # ENCERRAMENTO
    # ======================================

    def fechar(self):

        global arduino

        if arduino and arduino.is_open:
            arduino.close()

        self.destroy()


# ==========================================
# INICIAR APLICACAO
# ==========================================

if __name__ == "__main__":

    if not ARDUINO_KEY:
        print("AVISO: Configure a variavel ARDUINO_SECRET.")

    app = ProtecTI()
    app.mainloop()
