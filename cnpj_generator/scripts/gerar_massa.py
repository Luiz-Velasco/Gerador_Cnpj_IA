import os
import json
import google.genai as genai
import time
import csv
from datetime import datetime
from pathlib import Path

try:
    from dotenv import load_dotenv
except Exception:
    load_dotenv = None


def _carregar_env():
    """Carrega GOOGLE_API_KEY de um arquivo .env, se existir.

    - Preferencial: usa python-dotenv, se instalado.
    - Fallback: parser simples de .env (KEY=VALUE), para não depender do pacote.
    """

    base_dir = Path(__file__).resolve().parents[1]  # cnpj_generator/

    candidatos = [
        Path.cwd() / ".env",
        base_dir / ".env",
    ]

    # 1) Tenta via python-dotenv (se disponível)
    if load_dotenv is not None:
        for caminho in candidatos:
            if caminho.exists():
                load_dotenv(caminho)
                return str(caminho)
        return None

    # 2) Fallback: parser simples
    for caminho in candidatos:
        if not caminho.exists():
            continue
        try:
            for linha in caminho.read_text(encoding="utf-8").splitlines():
                linha = linha.strip()
                if not linha or linha.startswith("#"):
                    continue
                if "=" not in linha:
                    continue
                k, v = linha.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k and v and k not in os.environ:
                    os.environ[k] = v
            return str(caminho)
        except Exception:
            # Se não conseguir ler, ignora e continua
            continue

    return None

TIPOS_INFO = {
    "1": {
        "nome": "CNPJs Alfanuméricos Válidos",
        "categoria_prefixo": "tipo_1_",
    },
    "2": {
        "nome": "CNPJs Alfanuméricos Inválidos",
        "categoria_prefixo": "tipo_2_",
    },
    "3": {
        "nome": "CNPJs Numéricos (Legado)",
        "categoria_prefixo": "tipo_3_",
    },
}


ERROS_INVALIDOS_INFO = [
    ("caracteres_especiais", "Caracteres especiais (!@#$%&*)"),
    ("espaco_inicio", "Espaço no início"),
    ("espaco_meio", "Espaço no meio"),
    ("espaco_fim", "Espaço no fim"),
    ("letras_minusculas", "Letras minúsculas fora do padrão"),
    ("letras_maiusculas", "Letras maiúsculas fora do padrão"),
    ("apenas_letras", "Apenas letras (sem números)"),
    ("unicode", "Caracteres unicode (ç, á, ü)"),
    ("numeros_acentuados", "Números acentuados (1̄, 5́)"),
    ("menos_14", "Menos de 14 caracteres"),
    ("mais_14", "Mais de 14 caracteres"),
]


def _perguntar_int(pergunta, default=0):
    while True:
        val = input(pergunta).strip()
        if val == "":
            return int(default)
        try:
            n = int(val)
            if n < 0:
                raise ValueError
            return n
        except Exception:
            print("Valor inválido. Digite um inteiro >= 0 (ou Enter para 0).")


def _perguntar_breakdown_invalidos():
    print("\nConfiguração detalhada de INVÁLIDOS (tipo 2)")
    print("Informe a quantidade EXATA para cada tipo de erro (0 para não gerar).\n")

    breakdown = {}
    for _, label in ERROS_INVALIDOS_INFO:
        n = _perguntar_int(f"Digite quantos CNPJs deseja com {label.lower()}: ", default=0)
        breakdown[label] = n

    total = sum(breakdown.values())
    while True:
        resp = input(f"\nTotal solicitado de inválidos = {total} itens. Confirmar? (s/n): ").strip().lower()
        if resp in {"s", "n"}:
            break
        print("Resposta inválida. Digite 's' ou 'n'.")

    if resp == "n":
        return None, None

    return breakdown, total


def nomes_tipos_selecionados(tipos):
    return "; ".join(TIPOS_INFO[t]["nome"] for t in tipos if t in TIPOS_INFO)


def agrupar_por_tipo(dados, tipos):
    grupos = {t: [] for t in tipos}
    outros = []

    def classificar_item(item):
        # 1) Campo explícito "tipo" (preferencial)
        tipo_val = item.get("tipo")
        if tipo_val is not None:
            t = str(tipo_val).strip()
            if t in grupos:
                return t

        # 2) Prefixo padronizado na categoria
        categoria = str(item.get("categoria", ""))
        for t in tipos:
            prefixo = TIPOS_INFO.get(t, {}).get("categoria_prefixo")
            if prefixo and categoria.startswith(prefixo):
                return t

        # 3) Heurística por palavras-chave na categoria (fallback)
        c_low = categoria.lower()
        if "inval" in c_low or "invál" in c_low:
            return "2" if "2" in grupos else None
        if "numer" in c_low or "numér" in c_low:
            return "3" if "3" in grupos else None
        if "valid" in c_low or "válid" in c_low:
            return "1" if "1" in grupos else None

        return None

    for item in dados:
        t = classificar_item(item)
        if t is None:
            outros.append(item)
        else:
            grupos[t].append(item)

    return grupos, outros

# =====================================================================
# MENU DE OPÇÕES
# =====================================================================

def menu_principal():
    print("\n=== GERADOR DE MASSA CNPJ (IA GEMINI) ===\n")

    print("Escolha um ou mais tipos de massa (ex.: 1,3):")
    print("1 - CNPJs Alfanuméricos Válidos")
    print("2 - CNPJs Alfanuméricos Inválidos")
    print("3 - CNPJs Numéricos (Legado)")
    print("4 - Todos os Tipos")
    
    entrada = input("\nDigite a(s) opção(ões) desejada(s): ").strip()

    # Permite: "1", "1,3", "1 3", etc. A opção 4 equivale a selecionar 1,2,3.
    tokens = [t for t in entrada.replace(";", ",").replace(" ", ",").split(",") if t.strip()]
    if not tokens:
        print("Opção inválida. Usando padrão: 4 (Todos os Tipos).")
        tipos = ["1", "2", "3"]
    elif "4" in tokens:
        tipos = ["1", "2", "3"]
    else:
        tipos = sorted({t.strip() for t in tokens if t.strip() in {"1", "2", "3"}})
        if not tipos:
            print("Opção inválida. Usando padrão: 4 (Todos os Tipos).")
            tipos = ["1", "2", "3"]

    formatado = False
    if any(t in {"1", "2"} for t in tipos):
        resp = input("\nDeseja aplicar formatação (pontos/traços)? (s/n): ").lower()
        formatado = resp == "s"

    quantidade_por_tipo = None
    if any(t in {"1", "3"} for t in tipos):
        quantidade_por_tipo = int(
            input(
                "\nQuantos CNPJs deseja gerar POR TIPO selecionado (para tipos 1 e 3)? \
(para inválidos, você configurará por tipo de erro): "
            )
        )
    else:
        # Mantém compatibilidade com funções que esperam um número (mas o tipo 2 será controlado por breakdown)
        quantidade_por_tipo = 0

    invalid_breakdown = None
    qtd_invalidos_total = 0
    if "2" in tipos:
        while True:
            invalid_breakdown, qtd_invalidos_total = _perguntar_breakdown_invalidos()
            if invalid_breakdown is not None:
                break
            print("\nOk, vamos configurar novamente os inválidos...\n")

    quantidades_por_tipo = {}
    for t in tipos:
        if t == "2":
            quantidades_por_tipo[t] = int(qtd_invalidos_total)
        else:
            quantidades_por_tipo[t] = int(quantidade_por_tipo)

    return tipos, formatado, int(quantidade_por_tipo), quantidades_por_tipo, invalid_breakdown

# =====================================================================
# PROMPT GERADO DINAMICAMENTE
# =====================================================================

def gerar_prompt(tipos, formatado, quantidade_por_tipo, quantidades_por_tipo=None, invalid_breakdown=None):

    if quantidades_por_tipo is None:
        quantidades_por_tipo = {t: int(quantidade_por_tipo) for t in tipos}

    quantidade_total = sum(int(quantidades_por_tipo.get(t, 0)) for t in tipos)

    prompt = f"""
Gere EXATAMENTE {quantidade_total} itens em JSON (e SOMENTE JSON), seguindo este schema:

[
    {{
        "tipo": "1|2|3",
        "cnpj": "...",
        "categoria": "...",
        "descricao": "..."
    }}
]

REGRAS IMPORTANTES:
- Não inclua nada fora do JSON.
- Cada item deve ser único (NUNCA repita o campo "cnpj").
- Maximize diversidade: categorias e descrições devem ser diferentes entre si.
- Quanto maior a quantidade solicitada, maior deve ser a variedade de padrões.
- Só repita padrões/categorias se você realmente esgotar todas as variações possíveis.
- Use descrições bem distintas (setores, contextos, tamanhos de empresa, motivos de teste).
- Você deve gerar exatamente a quantidade por tipo solicitada:
"""

    for t in tipos:
        qtd_t = int(quantidades_por_tipo.get(t, 0))
        prompt += f"\n  - tipo {t}: {qtd_t} itens"

    prompt += f"""
 - O campo "tipo" é obrigatório e deve ser exatamente "1", "2" ou "3".
 - O campo "categoria" é obrigatório e deve começar com o prefixo do tipo:
     - tipo 1: "tipo_1_..."
     - tipo 2: "tipo_2_..."
     - tipo 3: "tipo_3_..."
 - Para facilitar auditoria, use categorias consistentes, por exemplo:
     - tipo 1: "tipo_1_valido_alfanumerico"
     - tipo 2: "tipo_2_invalido_alfanumerico"
     - tipo 3: "tipo_3_numerico_legado"
"""

    if formatado:
        prompt += """
REGRA DE FORMATAÇÃO (OBRIGATÓRIA PARA TODOS OS ITENS):
- TODOS os valores do campo "cnpj" devem conter pontuação (., / e -) — não pode haver itens "sem máscara".
- Para itens que forem 'válidos' ou 'numéricos', use a máscara exatamente como ##.###.###/####-##.
- Para itens alfanuméricos, use a mesma máscara (nas mesmas posições), mas com letras/números nos dígitos.
- Para itens inválidos, AINDA ASSIM aplique pontuação em todos, porém com a máscara propositalmente incorreta (ex.: separadores trocados, posições erradas, repetidos), mantendo pelo menos um dos separadores.
"""
    else:
        prompt += """
REGRA DE FORMATAÇÃO (OBRIGATÓRIA PARA TODOS OS ITENS):
- NENHUM valor do campo "cnpj" pode conter pontuação (., / ou -).
"""

    prompt += """
REGRAS DE VARIAÇÃO (para escalar com quantidade):
- Varie a posição e quantidade de letras/números nos alfanuméricos.
- Varie categorias e descrições de forma ampla (setores diferentes, motivos de teste diferentes).
- Em inválidos, distribua os tipos de erro ao longo da lista para não concentrar tudo em um padrão.
"""

    # Instruções por tipo selecionado
    if "1" in tipos:
        prompt += """
TIPO 1 (VÁLIDOS ALFANUMÉRICOS): gere CNPJs alfanuméricos válidos com 14 caracteres (mistura de letras + números).
"""

    if "2" in tipos:
        if invalid_breakdown:
            prompt += """
TIPO 2 (INVÁLIDOS ALFANUMÉRICOS): gere CNPJs inválidos com DISTRIBUIÇÃO CONTROLADA.

REGRA OBRIGATÓRIA (ALFANUMÉRICO DE VERDADE):
- TODO item do tipo 2 deve conter pelo menos 1 letra (A-Z) em algum lugar do campo "cnpj".
- NÃO gere itens que sejam apenas números (mesmo que tenham pontuação, espaços, caracteres especiais ou acentos em números).
- Mesmo nos casos de <14 ou >14 caracteres, ainda assim inclua letras (A-Z) junto com números.

REGRA OBRIGATÓRIA (COMPOSIÇÃO BASE 7+7):
- Considere como "comprimento" e "contagem" APENAS caracteres alfanuméricos ASCII (A-Z e 0-9). Ignore pontuação, espaços e quaisquer outros caracteres.
- Para todos os erros que NÃO sejam "Menos de 14 caracteres", "Mais de 14 caracteres" e "Apenas letras (sem números)":
    - Gere exatamente 14 caracteres alfanuméricos (A-Z/0-9) contendo exatamente 7 letras e 7 números.
    - Varie as posições (embaralhe bastante: não fixe letras sempre no começo ou sempre no fim).
- Para o erro "Apenas letras (sem números)":
    - Gere 14 caracteres contendo SOMENTE letras A-Z (0 números).
    - Varie bastante as letras e as posições (não repita padrões).
- Para o erro "Menos de 14 caracteres":
    - Gere menos que 14 caracteres alfanuméricos (A-Z/0-9).
    - Pode diminuir letras ou números, mas mantenha mistura (pelo menos 1 letra e 1 número).
- Para o erro "Mais de 14 caracteres":
    - Gere mais que 14 caracteres alfanuméricos (A-Z/0-9).
    - Pode aumentar letras ou números, mas mantenha mistura (pelo menos 1 letra e 1 número).
- Se o tipo de erro exigir inserir espaços, caracteres especiais, unicode ou números acentuados, esses caracteres podem aparecer no campo "cnpj" além dos alfanuméricos e NÃO entram na contagem acima.

REGRAS DE DISTRIBUIÇÃO (OBRIGATÓRIAS):
- Cada item inválido deve conter APENAS UM tipo de erro principal (não combine erros) para permitir contagem exata.
- Gere exatamente as quantidades abaixo (se algum for 0, não gere daquele tipo):
"""

            for label, qtd in invalid_breakdown.items():
                prompt += f"\n- Gere exatamente {int(qtd)} itens com erro do tipo: {label}."

            prompt += """

IMPORTANTE:
- Todos esses itens devem ser do tipo "2".
- A categoria deve começar com "tipo_2_".
"""
        else:
            prompt += """
TIPO 2 (INVÁLIDOS ALFANUMÉRICOS): gere CNPJs inválidos incluindo obrigatoriamente uma grande variedade destes erros (equilibre os erros ao longo da lista):

REGRA OBRIGATÓRIA (ALFANUMÉRICO DE VERDADE):
- TODO item do tipo 2 deve conter pelo menos 1 letra (A-Z) em algum lugar do campo "cnpj".
- NÃO gere itens que sejam apenas números (mesmo que tenham pontuação, espaços, caracteres especiais ou acentos em números).
- Mesmo nos casos de <14 ou >14 caracteres, ainda assim inclua letras (A-Z) junto com números.

REGRA OBRIGATÓRIA (COMPOSIÇÃO BASE 7+7):
- Considere como "comprimento" e "contagem" APENAS caracteres alfanuméricos ASCII (A-Z e 0-9). Ignore pontuação, espaços e quaisquer outros caracteres.
- Para todos os erros que NÃO sejam "Menos de 14 caracteres", "Mais de 14 caracteres" e "Apenas letras (sem números)":
    - Gere exatamente 14 caracteres alfanuméricos (A-Z/0-9) contendo exatamente 7 letras e 7 números.
    - Varie as posições (embaralhe bastante: não fixe letras sempre no começo ou sempre no fim).
- Para o erro "Apenas letras (sem números)":
    - Gere 14 caracteres contendo SOMENTE letras A-Z (0 números).
    - Varie bastante as letras e as posições (não repita padrões).
- Para o erro "Menos de 14 caracteres":
    - Gere menos que 14 caracteres alfanuméricos (A-Z/0-9).
    - Pode diminuir letras ou números, mas mantenha mistura (pelo menos 1 letra e 1 número).
- Para o erro "Mais de 14 caracteres":
    - Gere mais que 14 caracteres alfanuméricos (A-Z/0-9).
    - Pode aumentar letras ou números, mas mantenha mistura (pelo menos 1 letra e 1 número).
- Se o tipo de erro exigir inserir espaços, caracteres especiais, unicode ou números acentuados, esses caracteres podem aparecer no campo "cnpj" além dos alfanuméricos e NÃO entram na contagem acima.

- caracteres especiais (!@#$%&*)
- espaços no início, meio e fim
- letras minúsculas
- letras maiúsculas
- apenas letras (sem números)
- caracteres unicode (ç, á, ü)
- números acentuados (ex: 1̄, 5́)
- menos de 14 caracteres
- mais de 14 caracteres
"""

    if "3" in tipos:
        prompt += """
TIPO 3 (NUMÉRICOS): gere CNPJs apenas numéricos com 14 dígitos (formato tradicional).
"""

    if len(tipos) > 1:
        prompt += """
DISTRIBUIÇÃO: respeite as quantidades por tipo informadas.
ORDEM SUGERIDA: para reduzir erros, gere primeiro todos do TIPO 1, depois todos do TIPO 2, depois todos do TIPO 3.
"""

    return prompt

# =====================================================================
# CHAMADA A GEMINI
# =====================================================================

def gerar_massa(prompt):
    # Carrega .env (se existir) para evitar setar $env:... toda vez
    env_carregado_de = _carregar_env()

    try:
        api_key = os.environ["GOOGLE_API_KEY"]
    except KeyError:
        print("Variável de ambiente GOOGLE_API_KEY não definida.")
        if env_carregado_de is None:
            print("Dica: crie um arquivo .env em cnpj_generator/ com GOOGLE_API_KEY=... ou defina $env:GOOGLE_API_KEY no terminal.")
        else:
            print(f"Dica: um arquivo .env foi encontrado em: {env_carregado_de}, mas não continha GOOGLE_API_KEY=... (ou não foi possível ler).")
        return []

    client = genai.Client(api_key=api_key)

    max_tentativas = 5
    espera_segundos = 5
    ultimo_erro = None

    for tentativa in range(1, max_tentativas + 1):
        try:
            response = client.models.generate_content(
                model="gemini-2.0-flash",
                contents=prompt,
                config={
                    "response_mime_type": "application/json",
                    "temperature": 1.1,
                },
            )
            break
        except Exception as e:
            ultimo_erro = e
            msg = str(e)
            is_429 = (" 429 " in msg) or ("RESOURCE_EXHAUSTED" in msg) or ("rate" in msg.lower())

            if is_429 and tentativa < max_tentativas:
                print(
                    f"Erro 429/RESOURCE_EXHAUSTED (tentativa {tentativa}/{max_tentativas}). "
                    f"Aguardando {espera_segundos}s e tentando novamente..."
                )
                time.sleep(espera_segundos)
                espera_segundos = min(espera_segundos * 2, 60)
                continue

            print("Erro na chamada ao Gemini.")
            print(f"Detalhes: {type(e).__name__}: {e}")
            print(
                "Dicas: isso normalmente é limite de taxa (rate limit) ou cota. "
                "Tente reduzir a quantidade por tipo (ex.: 2 ou 5), aguarde 1-2 minutos e tente novamente. "
                "Se a mensagem mencionar 'model', tente trocar o model para 'gemini-1.5-flash'."
            )
            return []
    else:
        print("Erro na chamada ao Gemini.")
        print(f"Detalhes: {type(ultimo_erro).__name__}: {ultimo_erro}")
        return []

    texto = response.text

    try:
        inicio = texto.index("[")
        fim = texto.rindex("]") + 1
        return json.loads(texto[inicio:fim])
    except Exception:
        print("Erro ao processar JSON da IA")
        return []

# =====================================================================
# GERAR ARQUIVO TXT FORMATADO
# =====================================================================

def salvar_txt(dados, quantidade_por_tipo, tipos, formatado, quantidades_por_tipo=None, invalid_breakdown=None):
    base_dir = Path(__file__).resolve().parents[1]
    saida_dir = base_dir / "saida"
    saida_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    tipos_slug = "_".join(tipos)
    nome_arquivo = f"massa_cnpj_{timestamp}_tipos_{tipos_slug}.txt"
    caminho_arquivo = saida_dir / nome_arquivo

    with open(caminho_arquivo, "w", encoding="utf-8") as f:

        if quantidades_por_tipo is None:
            quantidades_por_tipo = {t: int(quantidade_por_tipo) for t in tipos}
        quantidade_total = sum(int(quantidades_por_tipo.get(t, 0)) for t in tipos)

        f.write("==============================================================\n")
        f.write("GERAÇÃO DE MASSA DE TESTE - CNPJ\n")
        f.write(f"Quantidade Total: {quantidade_total}\n")
        f.write("Quantidade por tipo:\n")
        for t in tipos:
            f.write(f"- tipo {t}: {int(quantidades_por_tipo.get(t, 0))}\n")
        f.write(f"Tipos Selecionados: {nomes_tipos_selecionados(tipos)}\n")
        f.write(f"Formatação Aplicada: {'Sim' if formatado else 'Não'}\n")
        f.write("==============================================================\n\n")

        f.write("CENÁRIOS COBERTOS (por tipo)\n")
        for t in tipos:
            qtd_t = int(quantidades_por_tipo.get(t, 0))
            if t == "1":
                f.write(f"- {TIPOS_INFO[t]['nome']} (qtd: {qtd_t})\n")
                f.write("  - 14 caracteres (considerando máscara quando aplicada)\n")
                f.write("  - Letras e números em posições variadas\n")
            elif t == "2":
                f.write(f"- {TIPOS_INFO[t]['nome']} (qtd: {qtd_t})\n")
                if invalid_breakdown:
                    f.write("  - Distribuição por tipo de erro (configurada na execução):\n")
                    for label, qtd in invalid_breakdown.items():
                        f.write(f"    - {label}: {int(qtd)}\n")
                else:
                    f.write("  - Erros: especiais, espaços, unicode, acentos, tamanho <14 e >14\n")
                f.write("  - Máscara propositalmente incorreta quando formatação estiver ativada\n")
            elif t == "3":
                f.write(f"- {TIPOS_INFO[t]['nome']} (qtd: {qtd_t})\n")
                f.write("  - 14 dígitos (formato tradicional)\n")
        if formatado:
            f.write("- Regra de formatação: TODOS os itens devem conter pontuação\n")
        else:
            f.write("- Regra de formatação: NENHUM item deve conter pontuação\n")
        f.write("\n")

        grupos, outros = agrupar_por_tipo(dados, tipos)
        i_global = 1

        for t in tipos:
            nome = TIPOS_INFO[t]["nome"]
            f.write("==============================================================\n")
            f.write(f"INÍCIO DA MASSA: {nome}\n")
            f.write("==============================================================\n\n")

            itens = grupos.get(t, [])
            if not itens:
                f.write("(Nenhum item foi identificado para este tipo na resposta da IA.)\n\n")
                continue

            for item in itens:
                f.write(f"[{i_global}]  CNPJ: {item.get('cnpj', '')}\n")
                f.write(f"     Categoria: {item.get('categoria', '')}\n")
                f.write(f"     Descrição: {item.get('descricao', '')}\n")
                f.write("--------------------------------------------------------------\n\n")
                i_global += 1

        if outros:
            f.write("==============================================================\n")
            f.write("ITENS NÃO CLASSIFICADOS (categoria não bateu com os tipos)\n")
            f.write("==============================================================\n\n")
            for item in outros:
                f.write(f"[{i_global}]  CNPJ: {item.get('cnpj', '')}\n")
                f.write(f"     Categoria: {item.get('categoria', '')}\n")
                f.write(f"     Descrição: {item.get('descricao', '')}\n")
                f.write("--------------------------------------------------------------\n\n")
                i_global += 1

    print(f"\nArquivo gerado: {caminho_arquivo}\n")

    return str(caminho_arquivo)


def salvar_json(dados, quantidade_por_tipo, tipos, formatado, quantidades_por_tipo=None, invalid_breakdown=None):
    base_dir = Path(__file__).resolve().parents[1]
    saida_dir = base_dir / "saida"
    saida_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    tipos_slug = "_".join(tipos)
    nome_arquivo = f"massa_cnpj_{timestamp}_tipos_{tipos_slug}.json"
    caminho_arquivo = saida_dir / nome_arquivo

    payload = dados
    try:
        with open(caminho_arquivo, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
    except Exception:
        # fallback sem indent caso algum item seja estranho
        with open(caminho_arquivo, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False)

    print(f"\nArquivo gerado: {caminho_arquivo}\n")
    return str(caminho_arquivo)


def salvar_csv(dados, quantidade_por_tipo, tipos, formatado, quantidades_por_tipo=None, invalid_breakdown=None):
    base_dir = Path(__file__).resolve().parents[1]
    saida_dir = base_dir / "saida"
    saida_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    tipos_slug = "_".join(tipos)
    nome_arquivo = f"massa_cnpj_{timestamp}_tipos_{tipos_slug}.csv"
    caminho_arquivo = saida_dir / nome_arquivo

    # Define colunas: prioriza schema esperado, mas inclui chaves extras se vierem
    fieldnames = ["tipo", "cnpj", "categoria", "descricao"]
    extras = []
    for item in dados or []:
        if not isinstance(item, dict):
            continue
        for k in item.keys():
            if k not in fieldnames and k not in extras:
                extras.append(k)
    fieldnames = fieldnames + extras

    with open(caminho_arquivo, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for item in dados or []:
            if isinstance(item, dict):
                writer.writerow(item)
            else:
                writer.writerow({"descricao": str(item)})

    print(f"\nArquivo gerado: {caminho_arquivo}\n")
    return str(caminho_arquivo)

# =====================================================================
# DESCRIÇÃO DOS CENÁRIOS
# =====================================================================

def descrever(tipos, formatado, quantidade_por_tipo, quantidades_por_tipo=None, invalid_breakdown=None):
    print("\n=== CENÁRIOS COBERTOS ===")
    if quantidades_por_tipo is None:
        quantidades_por_tipo = {t: int(quantidade_por_tipo) for t in tipos}
    print("Quantidade por tipo:")
    for t in tipos:
        print(f"- tipo {t}: {int(quantidades_por_tipo.get(t, 0))}")
    print(f"Quantidade total: {sum(int(quantidades_por_tipo.get(t, 0)) for t in tipos)}")

    if "1" in tipos:
        print(f"- {TIPOS_INFO['1']['nome']}")
        print("  - 14 caracteres (considerando máscara quando aplicada)")
        print("  - Letras e números em posições variadas")

    if "2" in tipos:
        print(f"- {TIPOS_INFO['2']['nome']}")
        if invalid_breakdown:
            for label, qtd in invalid_breakdown.items():
                print(f"  - {label}: {int(qtd)}")
        else:
            print("  - Caracteres especiais")
            print("  - Espaços em todas as posições")
            print("  - Letras minúsculas e maiúsculas")
            print("  - Unicode (ç, á, ü)")
            print("  - Números acentuados")
            print("  - <14 e >14 caracteres")

    if "3" in tipos:
        print(f"- {TIPOS_INFO['3']['nome']}")
        print("  - 14 dígitos")

    if formatado:
        print("- Regra de formatação: TODOS os itens devem conter pontuação")
    else:
        print("- Regra de formatação: NENHUM item deve conter pontuação")

    print("\n✔ Arquivo TXT gerado com sucesso\n")

# =====================================================================
# EXECUÇÃO PRINCIPAL
# =====================================================================

if __name__ == "__main__":
    tipos, formatado, quantidade_por_tipo, quantidades_por_tipo, invalid_breakdown = menu_principal()
    prompt = gerar_prompt(
        tipos,
        formatado,
        quantidade_por_tipo,
        quantidades_por_tipo=quantidades_por_tipo,
        invalid_breakdown=invalid_breakdown,
    )
    
    dados = gerar_massa(prompt)
    if dados:
        salvar_txt(
            dados,
            quantidade_por_tipo,
            tipos,
            formatado,
            quantidades_por_tipo=quantidades_por_tipo,
            invalid_breakdown=invalid_breakdown,
        )
        descrever(
            tipos,
            formatado,
            quantidade_por_tipo,
            quantidades_por_tipo=quantidades_por_tipo,
            invalid_breakdown=invalid_breakdown,
        )
    else:
        print("Falha ao gerar massa.")
