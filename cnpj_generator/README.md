# Gerador de Massa de CNPJ (Gemini)

Este projeto gera massa de CNPJs para testes usando a API do Google Gemini. O script principal é interativo (menu), gera um JSON via IA e salva um relatório em TXT.

## Visão geral (não técnica)

- Objetivo: gerar muitos exemplos de CNPJ para testes/QA rapidamente.
- Você escolhe os tipos de massa (ex.: válido, inválido, casos especiais), define a quantidade **por tipo** e se quer CNPJ **formatado** (`00.000.000/0000-00`) ou **sem formatação**.
- O projeto usa uma IA (Gemini) para criar uma lista grande e variada e salva tudo em um arquivo TXT na pasta `cnpj_generator/saida/`.
- Se a API estiver limitando temporariamente (erro 429), o script tenta novamente automaticamente (backoff).

## Visão geral (técnica)

- Linguagem: Python (recomendado 3.11) rodando em `.venv`.
- Integração IA: SDK `google-genai` (`google.genai`) com `GOOGLE_API_KEY`.
- Entrada:
	- CLI: `scripts/gerar_massa.py` (menu com multi-seleção de tipos, quantidade por tipo e opção de formatação).
	- GUI: `gui.py` (Tkinter) com checkboxes e botão “Gerar”.
- Prompt/contrato:
	- Gera um prompt com regras rígidas de consistência (formatação em todos ou em nenhum) e diversidade (evitar repetição).
	- Solicita resposta em JSON (`response_mime_type="application/json"`) com itens contendo campos como `tipo`, `cnpj`, `categoria`, `descricao`.
- Saída:
	- Gera um TXT por execução em `cnpj_generator/saida/`.
	- O TXT é separado por seções por tipo e inclui um resumo de “cenários cobertos”.
- Resiliência:
	- Retry automático com backoff para `429 RESOURCE_EXHAUSTED` (rate limit/quota temporário).
	- Se a conta estiver com `limit: 0` (sem cota/billing), é necessário ajustar cota/plano — o retry não resolve.

## Estrutura do projeto

```
cnpj_generator/
├─ main.py
├─ requirements.txt
├─ README.md
├─ .env.example
├─ scripts/
│  └─ gerar_massa.py
└─ saida/
```

## Requisitos

- Windows + PowerShell (exemplos abaixo)
- Python 3.10+ (recomendado 3.11)
- Chave da API do Gemini (Google AI Studio)

## 1) Criar e usar o ambiente virtual (.venv)

Recomendado para evitar conflito de dependências.

No PowerShell, na raiz do repositório (pasta pai de `cnpj_generator/`):

```powershell
python -m venv .venv
.
.venv\Scripts\Activate.ps1
```

Se o PowerShell bloquear o Activate, execute uma vez:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

## 2) Instalar dependências

Instale as dependências do projeto:

```powershell
cd cnpj_generator
python -m pip install -r requirements.txt
```

Observação: este projeto usa o pacote `google-genai` (módulo `google.genai`).

## 3) Configurar a chave do Gemini (GOOGLE_API_KEY)

Crie sua chave no Google AI Studio:

- https://aistudio.google.com/app/apikey

No PowerShell do VS Code (no mesmo terminal em que você vai executar o script), defina:

```powershell
$env:GOOGLE_API_KEY = "SUA_CHAVE_AQUI"
```

### Opção recomendada: usar arquivo .env (não precisa setar sempre)

1. Na pasta `cnpj_generator/`, copie o exemplo:

```powershell
Copy-Item .env.example .env
```

2. Edite o arquivo `cnpj_generator/.env` e preencha:

```text
GOOGLE_API_KEY=SUA_CHAVE_AQUI
```

3. Instale dependências (inclui `python-dotenv`) e rode normalmente.

Obs.: o `.env` está no `.gitignore` para evitar subir a chave sem querer.

Importante: o arquivo deve se chamar exatamente `.env` e ficar em `cnpj_generator/.env` (não coloque dentro de `.venv/`).

### Opção alternativa: variável permanente no Windows (User)

Se você preferir deixar a variável configurada no Windows (sem arquivo `.env`), rode uma vez no PowerShell:

```powershell
[Environment]::SetEnvironmentVariable("GOOGLE_API_KEY","SUA_CHAVE_AQUI","User")
```

Depois feche e reabra o VS Code/terminal para aplicar.

Importante:

- Não comite a chave em arquivos do projeto.
- Não compartilhe a chave em prints/threads.
- Se a chave vazar, revogue e gere outra no AI Studio.

## 4) Rodar o gerador de massa

### Opção A (recomendada): GUI (interface gráfica)

Com o terminal na pasta `cnpj_generator/`:

```powershell
python main.py
```

Alternativa: na raiz do repositório (pasta pai de `cnpj_generator/`), você pode usar o atalho:

```powershell
..\abrir_gui.bat
```

Obs.: a GUI usa Tkinter (normalmente já vem com o Python no Windows), então não adiciona dependências extras.

### Opção B: CLI (menu no terminal)

Com o terminal na pasta `cnpj_generator/`:

```powershell
python scripts/gerar_massa.py
```

O script vai perguntar:

- Um ou mais tipos (ex.: `1,3`)
- Se deve formatar (pontos/traços)
- Quantidade **por tipo** selecionado

Ao final, ele gera o arquivo:

- Um novo TXT por execução em `cnpj_generator/saida/`, por exemplo:
	- `massa_cnpj_20260109_120530_tipos_1_2.txt`

O TXT é separado por seções (uma por tipo), com marcadores como:

- `INÍCIO DA MASSA: CNPJs Alfanuméricos Válidos`
- `INÍCIO DA MASSA: CNPJs Alfanuméricos Inválidos`

## Usando no VS Code (dica de interpretador)

Para evitar “funciona no terminal A e falha no terminal B”, garanta que o VS Code está usando o Python do `.venv`:

1. Abra a Paleta de Comandos
2. Python: Select Interpreter
3. Escolha o interpretador em `.venv\\Scripts\\python.exe`

Depois disso, `python ...` no terminal do VS Code tende a apontar para o mesmo ambiente.

## Troubleshooting

### Erro: `No such file or directory: requirements.txt`

Você provavelmente está na pasta errada. Rode dentro de `cnpj_generator/`:

```powershell
cd cnpj_generator
python -m pip install -r requirements.txt
```

### Erro: `No module named 'google.genai'`

O pacote não foi instalado no ambiente que você está usando.

Solução (garante instalação no Python do `.venv`):

```powershell
cd D:\Gerador_CNPJ
.\.venv\Scripts\python.exe -m pip install -r cnpj_generator\requirements.txt
```

### Erro: `KeyError: 'GOOGLE_API_KEY'`

A variável de ambiente não foi definida no terminal atual.

```powershell
$env:GOOGLE_API_KEY = "SUA_CHAVE_AQUI"
python scripts/gerar_massa.py
```

Se você estiver usando `.env`, confirme que existe `cnpj_generator/.env` e que a linha está no formato:

```text
GOOGLE_API_KEY=SUA_CHAVE_AQUI
```

### Erro: `429 RESOURCE_EXHAUSTED` (quota/cota)

Isso significa que sua conta/projeto está sem cota para chamadas do Gemini (ou com limite do plano atual).

Como resolver:

1. Verifique cota/limites: https://ai.dev/rate-limit
2. Confira plano e faturamento (no AI Studio aparece “Configurar faturamento”)
3. Se necessário, habilite billing no projeto e tente novamente

Observação: quando a mensagem indicar `limit: 0`, normalmente não adianta só “esperar”, pois o projeto está sem cota liberada.

Obs.: o script já faz tentativas automáticas com backoff para 429 temporário, mas se a cota estiver realmente esgotada você precisará reduzir a quantidade por tipo ou aguardar a janela de limite.

### Erro: `No space left on device`

Seu disco ficou sem espaço durante a instalação das dependências.

- Libere espaço e rode novamente `python -m pip install -r requirements.txt`.

## Observações importantes sobre os dados

- O script pede que a IA devolva JSON e tenta processar a resposta.
- Para facilitar a separação por tipo no TXT, o prompt exige campos como `tipo` (1/2/3) e prefixos em `categoria` (ex.: `tipo_1_...`).
- Se a IA não seguir o padrão, o script tenta classificar por heurística; itens ainda assim não classificados aparecem em uma seção específica no TXT.

