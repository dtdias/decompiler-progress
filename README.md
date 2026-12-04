<p align="center">
  <strong>Português</strong> &nbsp;|&nbsp; <a href="./README.en.md">English</a>
</p>

<p align="center">
  <img src="docs/assets/readme-hero-pt.svg" alt="Progress R-Code Inspector transforma R-code OpenEdge em fonte .p documental e funções reconstruídas" width="100%" />
</p>

<p align="center">
  <strong>Abra o <code>.r</code>. Entenda o que ele contém.</strong><br />
  Inspetor estrutural de R-code Progress/OpenEdge, com fonte documental em CP850 e reconstrução parcial de funções validada por comportamento.
</p>

<p align="center">
  <a href="https://github.com/dtdias/decompiler-progress/releases/latest/download/progress-r-inspector-setup.exe"><img src="https://img.shields.io/badge/Baixar%20instalador%20para%20Windows-16a34a?style=for-the-badge&logo=windows&logoColor=white" height="56" alt="Baixar instalador para Windows (versão mais recente)" /></a>
</p>

<p align="center">
  <sub>
    <a href="https://github.com/dtdias/decompiler-progress/releases/latest/download/progress-r-inspector.exe">Executável portátil (.exe)</a> &nbsp;·&nbsp;
    <a href="https://github.com/dtdias/decompiler-progress/releases/latest/download/SHA256SUMS.txt">SHA256SUMS</a> &nbsp;·&nbsp;
    <a href="https://github.com/dtdias/decompiler-progress/releases/latest">Notas da versão</a>
    <br />
    Requer login no GitHub com acesso ao repositório. Instalador não assinado: o SmartScreen pode pedir confirmação. Testado no Windows 11.
  </sub>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12%2B-3776ab?logo=python&logoColor=white" alt="Python 3.12+" />
  <img src="https://img.shields.io/badge/Desktop-PySide6-41cd52?logo=qt&logoColor=white" alt="PySide6" />
  <img src="https://img.shields.io/badge/OpenEdge-12.2-0e7490" alt="OpenEdge 12.2" />
  <img src="https://img.shields.io/badge/Sa%C3%ADda-CP850-164e63" alt="Saída CP850" />
  <img src="https://img.shields.io/badge/release-v0.5.4-047857" alt="Release v0.5.4" />
  <img src="https://img.shields.io/badge/procedures%20decodificadas-452%20(corpus)-047857" alt="452 procedures decodificadas no corpus; 2420 SAME, 0 DIFF" />
  <img src="https://img.shields.io/badge/corpus-2420%20SAME%20(78%20vacuosos)%20%2F%200%20DIFF-047857" alt="Gate corpus v14: 2420 SAME (78 vacuosos), 0 DIFF" />
  <img src="https://img.shields.io/badge/testes-720%20(23%20ignorados)-047857" alt="720 testes" />
</p>

<p align="center">
  <a href="https://github.com/dtdias/decompiler-progress/releases/latest">Página da release</a>
  &nbsp;·&nbsp;
  <a href="#início-rápido">Início rápido</a>
  &nbsp;·&nbsp;
  <a href="#arquitetura">Arquitetura</a>
  &nbsp;·&nbsp;
  <a href="#reconstrução-funcional">Reconstrução funcional</a>
</p>

> Isto é um **inspetor e reconstrutor parcial**, não um descompilador geral. Tudo que é recuperado carrega proveniência (offset, regra, confiança). O que está fora do domínio provado é recusado, nunca adivinhado.

## Por que existe

Sistemas Progress/OpenEdge antigos costumam sobreviver só como R-code compilado: o `.p` original se perdeu, ficou desatualizado ou ninguém sabe qual versão gerou o `.r` em produção. Abrir esse binário e responder "o que este programa faz?" exige ferramenta própria.

O Progress R-Code Inspector lê o `.r` como dado não confiável, sem nunca executá-lo, e entrega três níveis de resposta:

1. **Estrutura**: segmentos, procedures, funções, assinaturas e versão do compilador.
2. **Fonte documental**: um `.p` em CP850 com textos e metadados recuperados como comentários.
3. **Reconstrução funcional**: para um subconjunto provado da linguagem, o código ABL equivalente, decodificado só a partir do `.r`.

## O que entrega

| Inspecionar | Documentar | Reconstruir |
| --- | --- | --- |
| Segmentos, registros de procedure/função, assinaturas, assinatura de versão OpenEdge 12.2 e relatório JSON com proveniência. | Fonte `.p` em CP850 (CRLF ou LF), com texto recuperado e metadados anotados, sem conversão silenciosa de encoding. | Funções, procedures internas com/sem `NO-UNDO` (parâmetros `INPUT`/`OUTPUT`/`INPUT-OUTPUT`, `INITIAL` restrito, `RETURN` com ou sem valor), e família `ASSIGN var = literal.`, decodificadas do binário, com validação opcional por compilação e comportamento. |

### Fluxo

```mermaid
flowchart LR
  A[Arquivo .r] --> B[Validar limites<br/>e segmentos]
  B --> C[Inspeção estrutural]
  C --> D[Relatório JSON<br/>com proveniência]
  C --> E[Fonte .p documental<br/>CP850]
  C --> F{FUNCTION/PROCEDURE<br/>no domínio provado?}
  F -- sim --> G[Decoder v10<br/>ABL reconstruído]
  F -- não --> H[Recusa explícita<br/>com motivo]
  G --> I[Compilar com OpenEdge<br/>opcional]
```

### Capacidades incluídas

- Leitura defensiva: offsets, tamanhos, segmentos e referências validados antes do uso; R-code nunca é executado.
- Inspeção de procedures internas, funções e assinaturas (parâmetros, tipos, retorno).
- Saída `.p` sempre em CP850; caracteres não representáveis são rejeitados com localização, nunca trocados por `?`.
- Classes de resultado honestas: `metadata`, `partial/non-compilable`, `compilable/unvalidated`, `compilation-validated`.
- Compilação opcional dos fontes gerados com OpenEdge configurado pelo usuário (executável, DLC, WRKDIR), em diretório temporário isolado.
- Aplicação desktop (PySide6) e CLI, com instalador Windows e executável portátil.
- Autoteste headless do binário empacotado: `progress-r-inspector.exe --self-test ENTRADA.r SAIDA_DIR`.

## Reconstrução funcional

Decoder **v14** (OpenEdge 12.2, perfil normal; v14 decodifica `APPLY evento TO THIS-PROCEDURE` e `APPLY evento TO handle-variável` (registro `0x1016`; evento lido do registro de string, com `:U` quando compilado assim), recusando FRAME estático e outros alvos com motivo nomeado; v13 reconhece referências de atributo `SESSION:ATRIBUTO` e `handle:ATRIBUTO` para ids verificados por compilação, sem procedure nova no corpus; v12 acrescenta `ENTRY` com delimitador e statement `CASE` sem `WHEN`; v11 acrescentou parâmetros e variáveis `HANDLE`/`COM-HANDLE`, com `HANDLE` marcado como equivalente a `WIDGET-HANDLE`). Inclui subconjunto FUNCTION e procedures internas com/sem `NO-UNDO`; regras derivadas em programas sintéticos, congeladas por hash e avaliadas em conjuntos independentes.

**Suportado:**

- `RETURN`, `IF … THEN … ELSE` (inclusive com blocos `DO`), `DO`, `DO v = a TO b [BY s]`, `DO WHILE`, `REPEAT`, `REPEAT WHILE` e `REPEAT v = a TO b [BY s]` com handlers padrão.
- `CASE` com `WHEN`, `OR WHEN` e `OTHERWISE`, incluindo ramos `DO` e `CASE` aninhado.
- `LEAVE` e `NEXT`, inclusive com rótulos.
- `ASSIGN` simples e múltiplo.
- Expressões aritméticas, de comparação e lógicas, incluindo `MODULO`.
- Builtins `ASC`, `CHR`, `LEFT-TRIM`, `RIGHT-TRIM`, `ABSOLUTE`, `DECIMAL`, `NUM-ENTRIES`, `ENTRY`, `LOOKUP`, `FILL`, `R-INDEX`, `ROUND`, `TRUNCATE`, `MONTH`, `DAY`, `YEAR`, `WEEKDAY`, `TRIM` com dois argumentos, `BEGINS`, `MATCHES`, `TRIM`, `SUBSTRING`, `CAPS`/`UPPER`, `LC`, `LENGTH`, `INDEX`, `INTEGER`, `STRING`, `REPLACE`.
- Operador unário `-` e atribuições múltiplas em qualquer posição.
- Chamadas entre funções, inclusive declaradas `FORWARD`.
- Constantes `INTEGER`, `CHARACTER`, `LOGICAL`, `DECIMAL` e `DATE`, e variáveis locais com `INITIAL`.
- Verificação de frame: referências fora do frame da função/procedure (globais) são recusadas.
- Procedures internas com ou sem `NO-UNDO`, parâmetros `INPUT`, `OUTPUT`, `INPUT-OUTPUT`, procedures sem parâmetros e `RETURN` com ou sem valor, nos casos testados.
- `RUN` de procedure interna identificada por nome CHARACTER constante, com `INPUT`, `OUTPUT` e `INPUT-OUTPUT` compatíveis; `RETURN-VALUE` sem argumentos; procedure sem áreas de variáveis, nos casos testados. Dependências para procedures não reconstruídas ficam registradas e não são validadas.
- Cada argumento `RUN` também exige tipo do nó raiz igual ao tipo do descritor. Endurecimento intencional além da regra congelada v10; scanner nos conjuntos de igualdade e corpus encontrou 0 divergências.
- Constantes `0x25` e referências `0x22` aceitam tipo externo igual ao interno ou promoção `(5,4)` DECIMAL←INTEGER observada no preflight; demais pares recusados. Desvio intencional além da v10, somente mais recusas.
- Expressões string exigem raiz CHARACTER; chamadas exigem tipo de retorno compatível com assinatura. Tipos internos de constantes/referências não são universalmente comparados à raiz: preflight encontrou exceções nos artefatos.
- `INITIAL` de parâmetros e locais em áreas UNDO e NO-UNDO: `INTEGER`, `CHARACTER`, `LOGICAL` e `?`, no subconjunto validado.
- Áreas UNDO/NO-UNDO e frames explícitos identificados no registro da procedure; referências globais são recusadas.

**Evidência:**

| Conjunto | Resultado |
| --- | --- |
| Corpus independente v10 | **882/882 SAME**, 0 DIFF; 28 procedures decodificadas. Três novas (`dvcs04:main`, `dvcs04at:main`, `es00121:pi-excel-estilo`) têm dependências RUN ausentes e não foram validadas; 18 `no_oracle` |
| Holdout-25 v10 | **352/352 SAME**, 0 DIFF; 10 recusas, incluindo 4 conservadoras de STORE para destino UNDO em procedure NO-UNDO |
| Corpus v12 (Etapa 32) | **902 SAME** (882 na v11; +20 todos em `dver02a.r`: `pi-trata-state` e `state-changed`, gate do produto sem injeção), 0 DIFF; **306 procedures decodificadas** (166 na v11), 158 compilações `compiled`. |
| Corpus v12 com extrator de oráculo da Etapa 33 (`gate-product-v12-x33`, CLI do produto, sem runner externo) | **2342 SAME** (era 902), 0 DIFF; 144 unidades `no-oracle` → `same`: 72 `pi-trata-state` e 72 chamadores `state-changed` (derivação 100, holdout 44). Holdout (split da Etapa 29): 728 SAME (era 288), 0 DIFF. |
| Validação com dependência decodificada (Etapa 32, runner `s33`, fora do repo) | 0 DIFF; sem texto injetado nos dois lados. Dos 72 `pi-trata-state` do runner, 47 são validadas também pelo gate do produto; 25 têm fonte só em compartilhamento de rede, fora de `referencias/`, e continuam sem oráculo no produto. |
| pi-trata-state (`CASE` vazio) | 140 `.r` decodificadas; 73 `same` no gate do produto (Etapa 33); 65 sem `.p/.w` pareado em `referencias/`; 2 (`dvwm11a`, `dvwm11atta`) recusadas por diretiva inline no arquivo |
| Chamadores de pi-trata-state (`state-changed`) | 73 `same` no gate do produto (Etapa 33); dependência `pi-trata-state` decodificada e validada |
| Corpus v11 (Etapa 29) | 882/882 SAME, 0 DIFF; 166 procedures decodificadas (28 antes), 156 compilações `compiled`. As 138 novas (handles) **não têm comparação comportamental**: 65 sem oráculo, 73 com dependência RUN não decodificada |
| Holdout-32 v12 | 0 SAME, 0 DIFF (40 unidades com status alterado na v12; sem oráculo comparável ou recusadas); 40 compilações `compiled` |
| Holdout-29 v11 | 0 SAME, 0 DIFF (43 unidades com status alterado; todas sem oráculo comparável ou com dependência ausente); 40 compilações `compiled` |

```mermaid
flowchart LR
  R[.r de entrada] --> D[Decoder v10]
  D --> P[ABL reconstruído]
  O[.p original<br/>só oráculo] --> H
  P --> H[Harness gerado<br/>OpenEdge batch]
  H --> C{Mesma saída<br/>e mesmas mensagens?}
  C -- sim --> S[SAME]
  C -- não --> X[DIFF: reprovar regra]
```

O `.p` original serve apenas como oráculo de validação; nunca é copiado para a saída.

## Arquitetura

```mermaid
flowchart TD
  U[CLI / Desktop PySide6] --> S[inspection_service]
  S --> B[binary_reader + segments<br/>leitura com limites]
  S --> P[procedure_records + procedure_targets<br/>estrutura]
  S --> F[function_decoder<br/>decoder v10: FUNCTION/PROCEDURE]
  S --> A[assign_decoder<br/>ASSIGN literal]
  S --> E[encoding + reconstruction<br/>.p CP850]
  S --> R[report<br/>JSON com proveniência]
  E --> V[openedge + generated_source_validation<br/>compilação opcional]
  G[function_gate] --> F
  G --> V
```

O código vive em [`src/progress_decompiler/`](src/progress_decompiler/). Perfis de detecção e de compilador ficam em [`profiles/`](src/progress_decompiler/profiles/). O empacotamento Windows fica em [`packaging/`](packaging/).

## Stack

| Camada | Escolha |
| --- | --- |
| Linguagem | Python 3.12+ |
| Interface | PySide6 (desktop) e `argparse` (CLI) |
| Alvo | R-code Progress OpenEdge 12.2 |
| Encoding de saída | CP850, CRLF ou LF |
| Validação | OpenEdge 12.2 em modo batch, opcional e configurado pelo usuário |
| Testes | `unittest` da biblioteca padrão |
| Distribuição | PyInstaller + Inno Setup |

## Início rápido

> Repositório privado exige acesso e login GitHub. Instalador per-user, sem assinatura; SmartScreen pode avisar. Testado apenas em Windows 11 (Sandbox, build 26100); outras versões, incluindo Windows 10, não verificadas. OpenEdge 12.2 opcional.

### Requisitos

- Windows com Python 3.12+.
- `PySide6` apenas para a aplicação desktop (`pip install -e .[desktop]`).
- OpenEdge 12.2 é opcional; sem ele, a ferramenta inspeciona, documenta e reconstrói, mas não promove resultados para `compilation-validated`.

### Usar o binário

Baixe [instalador](https://github.com/dtdias/decompiler-progress/releases/latest/download/progress-r-inspector-setup.exe) ou portátil `progress-r-inspector.exe` na [release mais recente](https://github.com/dtdias/decompiler-progress/releases/latest). Confira os hashes em `SHA256SUMS.txt`.

### Rodar do código

```powershell
$env:PYTHONPATH = "src"
python -m progress_decompiler --r-code caminho\programa.r
python -m progress_decompiler --r-code caminho\programa.r --output saida\programa.relatorio.json --source-output saida\programa.p --line-ending crlf
python -m progress_decompiler.app
```

Para compilar o `.p` gerado e promover o resultado a `compilation-validated`, informe os três parâmetros do OpenEdge:

```powershell
python -m progress_decompiler --r-code caminho\programa.r --output saida\programa.relatorio.json `
  --openedge-executable C:\Progress\DLC122\bin\_progres.exe --openedge-dlc C:\Progress\DLC122 --openedge-wrkdir C:\temp\oe-work
```

Na aplicação desktop, executável e versão do OpenEdge ficam nas configurações.

### Gerar o instalador

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File packaging\build_release.ps1 -Version 0.5.4
```

Gera `dist\progress-r-inspector.exe` e `installer-output\progress-r-inspector-setup.exe`, verificados por `packaging\verify_release.py`.

**Artefatos do CI (teste interno):** o job `build` de `.github/workflows/ci.yml` roda em `windows-2025` depois dos testes, em push e PR para `dev` e `main`. Ele gera o mesmo `.exe` e o instalador, roda o `--self-test` do `.exe` numa entrada sintética e publica `progress-r-inspector-ci-<sha>` (com `SHA256SUMS.txt`) como artefato de Actions por 7 dias. Esses artefatos são só para teste interno: não são releases, não são assinados e os hashes não coincidem com os do build local (o build não é reprodutível). A release continua manual, após auditoria. Dependências de build fixadas por versão e hash em `packaging\build-requirements.txt` (`pip install --require-hashes`); CI com Python 3.13.3 (igual ao build local); actions fixadas por SHA de commit. O `.exe` do CI difere do local em 118 928 bytes (Etapa 49); a origem desse resíduo não foi provada.

## Ícone

- Ícone do aplicativo: quadrado arredondado azul-petróleo, documento branco com `</>` e lupa âmbar. Aplicado ao `.exe` (PyInstaller), ao instalador (Inno Setup, `SetupIconFile` e ícone de desinstalação) e à janela Qt.
- Fonte editável: `packaging\icon\progress-r-inspector-icon.vectorcraft` (VectorCraft); exportação vetorial: `packaging\icon\progress-r-inspector-icon.svg`. PNGs `packaging\icon\icon-<tamanho>.png` (16 a 256 px, RGBA).
- `packaging\icon\progress-r-inspector.ico` e a cópia em `src\progress_decompiler\assets\` são gerados por `python packaging\make_icon.py` (stdlib; ICO com PNGs embutidos). Edite o fonte, exporte os PNGs e regere; `python packaging\make_icon.py --check` falha se os `.ico` estiverem desatualizados. `tests\test_app_icon.py` confere estrutura e bytes.

## Qualidade

```powershell
$env:PYTHONPATH = "src"; $env:QT_QPA_PLATFORM = "offscreen"
python -m unittest discover -s tests -p "test_*.py" -v
python -m compileall -q src tests packaging
git diff --check
```

Suíte padrão (release 0.5.4, `stage/52-app-icon`; badge acima): `Ran 720 tests in 131.891s`, `OK (skipped=23)` local, sem `PROGRESS_R_EVIDENCE_GATE` nem `PROGRESS_R_OPENEDGE_DLC`. Histórico da release 0.5.3: `Ran 712 tests in 155.863s`, `OK (skipped=23)`; execução opt-in com `PROGRESS_R_EVIDENCE_GATE=1` e `PROGRESS_R_OPENEDGE_DLC=C:\Progress\DLC122`: `Ran 712 tests in 342.949s`; `OK (skipped=1)` (skip: teste de sintaxe PowerShell, opt-in com `PROGRESS_R_TEST_POWERSHELL=1`). Histórico da release 0.5.2: `Ran 712 tests in 128.787s`, `OK (skipped=23)`; CI do PR #112 (`windows-latest`, sem `referencias/`): `Ran 712 tests`, `OK (skipped=51)`. Histórico da release 0.5.1: `Ran 695 tests`, `OK (skipped=23)`. Igualdade opt-in do decoder v11 (regra congelada `expr-29`, evidência local) e testes controlados de HANDLE dependem de evidências em `%USERPROFILE%\Documents\progress-r-evidence`, não versionadas. Testes que exigem evidências locais ou OpenEdge real dependem dessas configurações; para OpenEdge, `PROGRESS_R_OPENEDGE_DLC` deve apontar para instalação válida. No VS Code há configurações F5 para as suítes e para a aplicação desktop.

## Privacidade e operação

- Tudo roda localmente; nenhum arquivo é enviado para serviços externos.
- R-code de entrada é tratado como dado não confiável e **nunca é executado**.
- A compilação OpenEdge só acontece com configuração explícita do usuário, em diretório temporário isolado.
- O gate de comportamento executa apenas o harness gerado pela ferramenta, em modo batch e sem banco de dados.
- Arquivos de referência são somente leitura: nunca são renomeados, sobrescritos ou reescritos.

## Documentação

- [`PRD.md`](PRD.md): escopo, fases e gates do produto.
- [`docs/relatorio-final.md`](docs/relatorio-final.md): relatório final do projeto (status de cada requisito do PRD, limites, pendências do usuário).
- [`PROGRESSO.md`](PROGRESSO.md): estado atual e plano por etapas.
- [`docs/guia-de-uso.md`](docs/guia-de-uso.md): guia de uso (instalação, pasta de saída, leitura dos resultados, linha de comando e limites).
- [`docs/progresso-historico.md`](docs/progresso-historico.md): histórico com evidências e hashes.
- [`docs/phase-1-verification.md`](docs/phase-1-verification.md): verificação da Fase 1.
- [`docs/format-observations.md`](docs/format-observations.md): observações sobre o formato R-code.
- [`AGENTS.md`](AGENTS.md): regras operacionais do repositório.

## Release 0.5.4

- Novidade: ícone do programa no `progress-r-inspector.exe`, no instalador (`progress-r-inspector-setup.exe`, ícone do assistente e da desinstalação), nos atalhos criados pelo instalador e na janela. Fonte e seção `## Ícone` acima.
- Programa e métricas iguais à 0.5.3: mesmo código do decoder (v14) e da regra congelada; `gate-product-v14` (3317 unidades, 390 `.r`): 2420 SAME, 0 DIFF; 452 procedures e 20 funções; `same` 252 = 28 com lógica observável + 224 sem lógica observável.
- Versão: `pyproject.toml` 0.5.4 (fonte única); `progress-r-inspector.exe` FileVersion/ProductVersion 0.5.4; instalador ProductVersion 0.5.4.
- Limites iguais à 0.5.3: inspetor com reconstrutor parcial, não descompilador geral; testado só em Windows 11 (Sandbox, build 26100); binários não assinados (SmartScreen); pendências do usuário no relatório final.
- Assets da release: `progress-r-inspector-setup.exe`, `progress-r-inspector.exe` e `SHA256SUMS.txt`.

## Release 0.5.3

- Produto igual à 0.5.2: mesmo código em `src/` (decoder v14, regra congelada e gate `gate-product-v14` inalterados). Muda a versão, para os binários se distinguirem: `pyproject.toml` 0.5.3 (fonte única), `progress-r-inspector.exe` e instalador com FileVersion/ProductVersion 0.5.3.
- Novidades: relatório final do projeto, [`docs/relatorio-final.md`](docs/relatorio-final.md) (pt-BR) e [`docs/final-report.md`](docs/final-report.md) (en), com o status de cada requisito do PRD, os limites e as pendências que dependem do usuário.
- CI: o job `build` gera instalador e `.exe` só como artefatos internos de teste (Etapas 48 e 49). Dependências de build fixadas por hash, Python 3.13.3, actions por SHA de commit. Nenhuma release é publicada pelo CI.
- Métricas iguais à 0.5.2: 452 procedures e 20 funções decodificadas; gate `gate-product-v14` (3317 unidades, 390 `.r`): 2420 SAME, 0 DIFF; unidades `same`: 252 = 28 com lógica observável + 224 sem lógica observável.
- Limites iguais à 0.5.2: produto é inspetor com reconstrutor parcial, não descompilador geral; testado só em Windows 11 (Sandbox, build 26100); binários não assinados (SmartScreen); pendências do usuário no relatório final.
- Assets da release: `progress-r-inspector-setup.exe`, `progress-r-inspector.exe` e `SHA256SUMS.txt`.

## Release 0.5.2

- Versão no `progress-r-inspector.exe` portátil: FileVersion e ProductVersion vêm de `pyproject.toml` (fonte única), conferidos por `packaging\verify_release.py --product-exe`. O instalador usa a mesma versão.
- Guia de uso: [`docs/guia-de-uso.md`](docs/guia-de-uso.md) (pt-BR) e [`docs/user-guide.md`](docs/user-guide.md) (en), linkados neste README.
- CI: `.github/workflows/ci.yml` em `windows-2025`, Python 3.13, em push e PR para `dev` e `main`: compileall, suíte padrão e `git diff --check`. Desde a Etapa 48, o job `build` gera instalador e exe como artefatos de teste interno (7 dias, não assinados, hashes diferentes do build local); a release continua manual, a partir do build local auditado.
- Decoder v14 e métricas iguais à 0.5.x: 452 procedures e 20 funções decodificadas no corpus; gate `gate-product-v14` (3317 unidades, 390 `.r`): 2420 SAME, 0 DIFF. Unidades `same`: 252 = 28 com lógica observável + 224 sem lógica observável.
- Limites (iguais à 0.5.1): `APPLY` sem validação comportamental; multi-`APPLY`, evento variável e alvo FRAME estático continuam recusados; `CASE` decodificado só quando vazio; programas de tela bloqueados no escopo global de variáveis de módulo; mensagens não são comparadas; testado apenas em Windows 11 (Sandbox, build 26100); binários não assinados (SmartScreen); gate de descompilação funcional geral não atingido: o produto é um reconstrutor parcial.
- Assets da release: `progress-r-inspector-setup.exe`, `progress-r-inspector.exe` e `SHA256SUMS.txt`.

## Release 0.5.1

- Saída mais limpa: o aviso de não validado (comentário `BEHAVIOUR`, "apenas compilação") saiu do `.p` gerado, da aba Código .p e dos logs. A classificação continua no relatório JSON: `procedure_type_provenance[].behaviour_evidence: none-for-rule` e `result_class`. O cabeçalho do `.p` mantém `Result: PARTIAL NON-COMPILABLE`.
- Decoder v14 e métricas iguais à 0.5.0: 452 procedures e 20 funções decodificadas no corpus; gate `gate-product-v14` (3317 unidades, 390 `.r`): 2420 SAME, 0 DIFF. Unidades `same`: 252 = 28 com lógica observável + 224 sem lógica observável (146 no-op `pi-trata-state`/`state-changed`, 78 `local-exit` vacuosos).
- Etapas 43 e 44 registradas (medições negativas, sem mudança de produto): FIND sem ganho; SYSTEM-DIALOG e outros sem tamanho provado; FOR EACH com layout não derivado e ganho não medido. A expansão do decoder fica encerrada por ora; o próximo foco é produção (Fase 4 do PRD).
- Limites (iguais à 0.5.0): `APPLY` sem validação comportamental (efeito de UI; os 78 `SAME` vacuosos não contam); multi-`APPLY`, evento variável e alvo FRAME estático continuam recusados; `CASE` decodificado só quando vazio; programas de tela bloqueados no escopo global de variáveis de módulo; mensagens não são comparadas; testado apenas em Windows 11 (Sandbox, build 26100); binários não assinados (SmartScreen); o `.exe` portátil não tem recurso de versão; gate de descompilação funcional geral não atingido: o produto é um reconstrutor parcial.
- Assets da release: `progress-r-inspector-setup.exe`, `progress-r-inspector.exe` e `SHA256SUMS.txt`.

## Release 0.5.0

- Decoder v14: statement `APPLY "CLOSE" TO THIS-PROCEDURE` ou para variável handle (evento literal, com ou sem `:U`). Recusas nomeadas: alvo FRAME estático, evento variável (nó de variável) e duas `APPLY` na mesma procedure. Layout verificado em 42 compilações controladas OpenEdge 12.2 (temp isolado).
- Procedures decodificadas no corpus: 306 (v0.4.0, decoder v13) → 452 (v0.5.0, decoder v14, +146, todas `local-exit`: 145 de programas de tela e 1 ambígua). Funções decodificadas: 20 → 20. Mesmas unidades, comparação: unidades `same` 174 → 252 (procedures 155 → 233; funções 19 → 19).
- Gate `gate-product-v14` (3317 unidades, 390 `.r`): 2420 SAME, 0 DIFF; 164 compilações `compiled`; mensagens iguais em 42 chamadas.
- Composição das 252 unidades `same`: 9 procedures e 19 funções com lógica observável; 146 `pi-trata-state`/`state-changed` com CASE vazio (no-op); 78 `local-exit` vacuosos (sem parâmetro nem retorno; o `APPLY` não é observado pelo harness, `RV=V0:`, sem mensagens). Total: 9 + 19 + 146 + 78 = 252. Resumo: 224 de 252 unidades `same` sem lógica observável (146 no-op `pi-trata-state`/`state-changed` + 78 `local-exit` vacuosos); 28 observáveis (9 procedures + 19 funções). Classe: 218 `no-oracle`; 2 `dependency-not-decoded`.
- Validação comportamental do `APPLY`: nenhuma. Os 78 `SAME` vacuosos não contam como validação de efeito.
- Pareamento de oráculo (Etapa 39, medição): 218 decodificadas sem oráculo. Correções candidatas somariam até +168 decodificadas e +21 observáveis recusadas (17 dependem de banco), mas nenhuma foi implementada nesta release. Ganho de oráculo observável (projeção): 2 unidades, SAME não medido; 1 observável decodificada sem oráculo não ganha com nenhuma correção.
- Limites:
  - `APPLY` sem validação comportamental (efeito de UI); multi-`APPLY` e alvo variável ou FRAME estático continuam recusados.
  - `CASE` decodificado só quando vazio.
  - Atributos `SESSION`/handle: verificados só em compilações sintéticas.
  - Programas de tela ficam bloqueados no escopo global de variáveis de módulo (Etapa 35); o foco segue em programas sem tela.
  - Validação real limitada por oráculo (104 das 475 observáveis recusadas têm oráculo; 91 dependem de banco) e por banco (validação de banco exige base de teste, fora do escopo).
  - Mensagens não são comparadas; o gate compara retorno e parâmetros.
  - Holdout lido nas Etapas 38 e 39: a próxima regra do decoder precisa de holdout novo.
  - Testado apenas em Windows 11 (Sandbox, build 26100); binários não assinados (SmartScreen); o `.exe` portátil não tem recurso de versão; o instalador tem ProductVersion `0.5.0` gravado com espaços de preenchimento.
  - Gate de descompilação funcional geral não atingido: o produto é um reconstrutor parcial.

## Release 0.4.0 e notas de escopo

- Decoder v13: referências de atributo (`SESSION:DISPLAY-TYPE`, `handle:SCREEN-VALUE`, ...) decodificam só para objeto `SESSION` ou variável-handle e só para ids de atributo compilados. Handle como resultado e objetos estáticos (`FRAME x:HANDLE`) continuam recusados com motivo nomeado. No corpus, nenhuma procedure decodificada usa atributo: a forma é verificada em compilações sintéticas OpenEdge 12.2.
- Procedures decodificadas no corpus: 28 → 166 (v11) → 306 (v12) → 306 (v13, sem ganho) → 452 (v14, +146, todas `local-exit` de programas de tela; 78 `SAME` sem efeito observável, 68 sem oráculo). Gate `gate-product-v14` (3317 unidades, 390 `.r`): 2420 SAME, 0 DIFF.
- Comportamento comparado com o original (gate v14): 252 unidades `same` (233 procedures e 19 funções). Dessas, 146 procedures são `pi-trata-state` (73) e chamadores `state-changed` (73): `pi-trata-state` tem CASE vazio, então o comportamento verificado é um no-op e esses SAME não provam lógica de CASE. Mais 78 procedures `local-exit` (decodificadas na v14): são vacuosas, porque não têm parâmetro nem retorno e o `APPLY` não é observado pelo harness (`RV=V0:`, sem mensagens). Os 9 restantes são procedures comparadas de fato.
- Classes (não confundir): compilação OpenEdge (158 unidades compiladas) não é comportamento. 150 unidades `no-oracle` são só compiladas; 2 `dependency-not-decoded` não contam como validadas.
- Mensagens não são comparadas: o gate compara retorno e parâmetros; mensagens iguais em 42 chamadas.
- Limites: CASE só vazio; 25 oráculos só existem em rede e 8 têm cópia divergente, fora da validação; handles recusados além das formas compiladas; programas de tela ficam bloqueados no escopo global de variáveis de módulo (Etapa 35: investigação, sem ganho; foco passa a programas sem tela).
- Aviso: `HANDLE` é equivalente a `WIDGET-HANDLE` (indistinguíveis no R-code); o `.p` marca `TYPE provenance` e `BEHAVIOUR` (apenas compilação); o relatório traz `procedure_type_provenance`.
- Testado apenas em Windows 11 (Sandbox, build 26100); outras versões não verificadas. Binários não assinados (SmartScreen); sem CI limpa; o `.exe` portátil não tem recurso de versão. Gate de descompilação funcional geral não atingido.

## Release 0.3.0 (escopo anterior)

- Decoder v11: parâmetros e variáveis `HANDLE` (código 10) e `COM-HANDLE` (código 14) são reconstruídos como declaração e atribuição; tipos desconhecidos são recusados com o código nomeado.
- Procedures decodificadas no corpus: 28 → 166. Gate corpus v11: 882 SAME, 0 DIFF.
- 138 procedures novas são só compiladas (sem comparação comportamental): 65 sem oráculo, 73 dependem de `pi-trata-state`, não decodificada.
- Aviso: `HANDLE` é equivalente a `WIDGET-HANDLE` (indistinguíveis no R-code); o `.p` marca `TYPE provenance` e `BEHAVIOUR` (apenas compilação); o relatório traz `procedure_type_provenance`.
- Testado apenas em Windows 11 (Sandbox, build 26100); outras versões não verificadas. Binários não assinados; sem CI limpa. Gate funcional geral não atingido.

## Release 0.2.0 (escopo anterior)

- Inclui inspeção estrutural e reconstrução parcial: família `ASSIGN`, subconjunto `FUNCTION` e decoder de procedures v10 com `RUN` interno restrito. Saídas classificadas como metadata, partial/non-compilable, compilable/unvalidated ou compilation-validated; último estado exige validação OpenEdge configurada.
- Procedures com dependências `RUN` ausentes não foram validadas. Não é descompilador geral; equivalência de comportamento só comprovada nos vetores testados. Veja [notas completas](https://github.com/dtdias/decompiler-progress/releases/latest).

- Não é um descompilador geral. Procedures com/sem `NO-UNDO`, `INITIAL` restrito, sem parâmetros/áreas e `RUN` interno são aceitos apenas no subconjunto provado. `RUN` externo, dinâmico/VALUE, por handle, `NO-ERROR`, incompatibilidade/conversão de tipos, `EXTENT`, referências globais, `INITIAL DATE/DECIMAL` em área UNDO e função com local UNDO permanecem recusados. As três procedures decodificadas com dependências RUN ausentes não foram validadas. Recuperação geral de procedures não provada. Parâmetros/variáveis `HANDLE` (código 10, equivalente a `WIDGET-HANDLE`, não distinguível no R-code) e `COM-HANDLE` (código 14) são reconstruídos só como declaração e atribuição; operações sobre handle, comparação e atributos são recusadas, e a validação comportamental das procedures com handle ainda não existe. O `.p` marca cada uma dessas procedures com `TYPE provenance` (equivalência) e `BEHAVIOUR` (apenas compilação); o relatório traz `procedure_type_provenance` com `behaviour_evidence: none-for-rule`. A palavra-chave original `WIDGET-HANDLE` não é recuperável. Permanecem fora do domínio bloco principal, banco (`FOR EACH`, `FIND`, buffers), handlers explícitos, `TRANSACTION`, `DO` de linha única, globais/shared, parâmetros `OUTPUT` em FUNCTION, perfil MIN-SIZE e builtins não testados.
- A equivalência de comportamento é demonstrada apenas para os vetores de entrada testados.
- Fase 1 atendida com ressalvas: testado apenas em Windows 11 (Sandbox, build 26100); outras versões, incluindo Windows 10, não verificadas. Sem assinatura e sem CI limpa; cancelamento ocorre entre fases; codepage pode ser desconhecido. Gate funcional geral não atingido.

---

Feito para que R-code legado volte a ser lido por pessoas.

Desenvolvido por **Daniel Trajano Dias** · [`@dtdias`](https://github.com/dtdias)
