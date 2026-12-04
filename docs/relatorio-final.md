# Relatório final do projeto — Progress R-Code Decompiler

- **Data-base:** 2026-12-03 (Etapa 50, fechamento; atualizado nas Etapas 51 e 52).
- **Release mais recente:** ver `gh release view` ou a página de releases; na preparação da Etapa 52, v0.5.4 (prevista; ver a linha da tabela).
- **Histórico de `dev` e CI:** PROGRESSO §1 e `docs/progresso-historico.md`.
- **Versão em inglês:** `docs/final-report.md`.

Este relatório compara o estado do produto com o PRD (`PRD.md`) e separa o que está provado do que não está. Cada número tem origem indicada (seção do `PROGRESSO.md`, `docs/progresso-historico.md`, teste ou release). Quando um item não foi provado, o relatório diz isso.

## Resumo em 1 minuto

- **O que é:** inspetor de R-code com reconstrutor parcial. Não é descompilador geral.
- **O que entrega:** inspeção estática de `.r` (SHA-256, offsets, strings); nomes e assinaturas de procedures; `.p` em CP850 para um subconjunto de procedures e FUNCTIONs do OpenEdge 12.2, com proveniência e marcação de não compilabilidade.
- **O que não entrega:** descompilação geral; FOR EACH, FIND com WHERE, buffers, transações e RUN externo/dinâmico (recusados); validação com banco de dados.
- **Estado:** gate de descompilação funcional atendido só no subconjunto testado. Fases 0, 1 e 2 atendidas (com ressalvas ou no subconjunto testado); Fase 3 não atendida e encerrada; Fase 4 parcial.
- **Releases:** ver §2. A v0.5.4 tem publicação prevista na Etapa 52; se abortar, a linha volta a ser "não publicada".
- **Limite-chave:** o PRD §14 proíbe a alegação de "descompilador de `.r` para `.p`". Não use essa alegação.
- **Pendências do usuário:** teste em Windows 10, assinatura digital e homologação por usuários; opcionais: utilitários de banco e diagnóstico para suporte (§9).

## Sumário

1. [Classe do produto (conclusão)](#1-classe-do-produto-conclusão)
2. [Releases publicadas](#2-releases-publicadas)
3. [Status dos requisitos funcionais (PRD §6)](#3-status-dos-requisitos-funcionais-prd-6)
4. [Critérios do MVP (PRD §11)](#4-critérios-do-mvp-prd-11)
5. [Roadmap (PRD §12) e definição de pronto (PRD §14)](#5-roadmap-prd-12-e-definição-de-pronto-prd-14)
6. [Estado do decoder](#6-estado-do-decoder)
7. [Por que a expansão foi encerrada](#7-por-que-a-expansão-foi-encerrada)
8. [Onde retomar (se houver nova fase)](#8-onde-retomar-se-houver-nova-fase)
9. [Pendências que dependem do usuário](#9-pendências-que-dependem-do-usuário)
10. [Como manter e retomar](#10-como-manter-e-retomar)
11. [Limites declarados](#11-limites-declarados)
12. [Glossário](#12-glossário)

## 1. Classe do produto (conclusão)

O produto é um **inspetor de R-code com reconstrutor parcial**. Ele:

- inspeciona `.r` de forma estática, sem executar R-code (RF-02; RF-03 parcial);
- recupera nomes e assinaturas de procedures (RF-04);
- gera `.p` em CP850 para um subconjunto de procedures e FUNCTIONs do OpenEdge 12.2, com proveniência e marcação de não compilabilidade (RF-06, RF-07, RF-08, RF-11);
- valida compilação e comportamento apenas no subconjunto testado.

O produto **não é um descompilador geral de `.r` para `.p`**. O gate de "descompilação funcional" do PRD §11 foi atingido somente para o subconjunto de FUNCTION e procedures testadas (ver §4).

Sobre divulgação:

- O PRD §14 proíbe a alegação comercial de "descompilador de `.r` para `.p`" enquanto não houver recuperação funcional comprovada além de strings e assinaturas.
- Essa alegação não deve ser usada em material de divulgação.
- O README já afirma "Não é um descompilador geral" (seção de limitações).

## 2. Releases publicadas

Fonte: `gh release list` (2026-12-03) e `docs/progresso-historico.md`.

| Versão | Data (UTC) | Estado | Conteúdo principal | Origem |
|---|---|---|---|---|
| v0.1.0 | — | retirada | Pré-release com falsa tradução de `INITIAL` em parâmetro (v5/v6). Removida. | histórico, Etapa 21 e seguintes |
| v0.1.1 | 2026-11-12 | pre-release | Inspetor + reconstrutor parcial; decoder v7; sem procedures. | `gh release list`; histórico |
| v0.2.0 | 2026-11-13 | release | "inspetor + reconstrutor parcial" | `gh release list` |
| v0.2.1 | 2026-11-26 | release | Correção de travamento e usabilidade da GUI. SHA256SUMS com 2 binários. | `gh release list`; histórico (PR #93/#94) |
| v0.3.0 | 2026-11-26 | release | Decoder v11 (HANDLE/COM-HANDLE). Gate v11: 882 SAME, 0 DIFF. | `gh release list`; PROGRESSO §1 Etapa 29 (gate) e 30 (release) |
| v0.4.0 | 2026-11-27 | release | Decoder v13 (306 procedures). Gate v13: 2.342 SAME, 0 DIFF. | `gh release list`; PROGRESSO §1 Etapa 36 |
| v0.5.0 | 2026-11-27 | release | Decoder v14 (452 procedures). Gate: 2.420 SAME, 0 DIFF. | `gh release list`; PROGRESSO §1 Etapa 40 |
| v0.5.1 | 2026-12-02 | release | Saída mais limpa (aviso "não validado" removido da aba `.p`, mantido no JSON). | `gh release list`; PROGRESSO §1 Etapa 42/45 |
| v0.5.2 | 2026-12-02 13:59Z | `latest`, não pre-release | Versão no `.exe` portátil; guia de uso pt-BR/en; CI de testes e build. | `gh release view v0.5.2`; PROGRESSO §1 Etapa 47 |
| v0.5.3 | 2026-12-03 | `latest`, não pre-release | Relatório final e CI; programa igual à v0.5.2. | `gh release view v0.5.3`; PROGRESSO §1 Etapa 51 |
| v0.5.4 | 2026-12-03 | `latest`, não pre-release (ver nota 1) | Ícone do programa no `.exe`, no instalador e na janela; programa igual à v0.5.3. | `gh release view v0.5.4`; PROGRESSO §1 Etapa 52 |

Nota 1: a v0.5.4 tem publicação prevista na Etapa 52. Se abortar, a linha volta a ser "não publicada".

Assets da v0.5.2 (`gh release view v0.5.2`):

- `progress-r-inspector-setup.exe`: 47.888.192 B; sha256 `8c452429366e065697bd79b758488d02541b170319d3f5bc475c23f19e024539`
- `progress-r-inspector.exe`: 45.995.049 B; sha256 `3550a0ee7223cb8bd5d66d813076d961ba34222d4b68e90556a41c2716e881d3`
- `SHA256SUMS.txt`

### Binários e homologação

- Os binários não são assinados (SmartScreen pode avisar).
- Homologação de instalação: Windows 11 (Sandbox, build 26100), `status: pass` nas releases 0.3.0, 0.4.0, 0.5.0, 0.5.2 e 0.5.3 (PROGRESSO §1, etapas correspondentes; a 0.5.3 na Etapa 51).
- Windows 10 não foi testado.

## 3. Status dos requisitos funcionais (PRD §6)

Legenda: **Atendido** = critério de aceite cumprido com evidência; **Parcial** = cumprido em parte, limite descrito; **Não atendido** = não implementado; **Bloqueado** = depende de ação externa.

| ID | Prio | Requisito (resumo) | Status |
|---|---|---|---|
| RF-01 | P0 | Adicionar/remover `.r`, pasta, arrastar/soltar; lista com caminho, tamanho, status; entradas inválidas com mensagem | Atendido |
| RF-02 | P0 | Inspeção estática: SHA-256, cabeçalho em hex, strings, referências, com offsets | Atendido |
| RF-03 | P0 | Versão/família/codepage com evidência, ou `desconhecido` | Parcial |
| RF-04 | P0 | Com `matador.r`, identificar os 12 nomes; tipos não interpretados ficam como estão | Atendido |
| RF-05 | P0 | Lote e logs: progresso, resultado independente por arquivo, diagnóstico de falha | Atendido |
| RF-06 | P0 | Exportação em CP850, sem substituição silenciosa | Atendido |
| RF-07 | P0 | Proveniência: offsets, regra/parser, confiança | Atendido |
| RF-08 | P0 | Saída honesta: sem ABL não comprovado; trechos indecidíveis sinalizados | Atendido (com ressalva) |
| RF-09 | P1 | Parser de segmentos e opcodes por versão, verificável em amostras | Parcial |
| RF-10 | P1 | Controle: IF/THEN/ELSE, DO, FOR EACH, ASSIGN, RUN, expressões, com testes por construção | Parcial |
| RF-11 | P1 | Gerar `.p` a partir de IR; preservar lógica provada; marcar compilabilidade | Parcial |
| RF-12 | P1 | Indexar `referencias/` recursivamente; pares `.p`/`.w` × `.r`; órfãos, ambiguidades; nunca falsificar com fonte | Parcial |
| RF-13 | P1 | Validação opcional via OpenEdge em temp configurado; original intocado | Atendido |
| RF-14 | P2 | Visualizador: hexdump, segmentos, árvore de procedures, código, diff | Parcial |
| RF-15 | P2 | Perfis de versões múltiplas, habilitados só com corpus | Não atendido |
| RF-16 | P0 | Config persistente em `%APPDATA%\ProgressRInspector\config.json`; saída padrão `C:\` | Atendido |

### Evidência e limites por requisito

- **RF-01 — Atendido**
  - Evidência: `gui/main_window.py` (`dragEnterEvent` linha 809, `dropEvent` linha 815); `tests/test_gui_smoke.py`, `tests/test_input_model.py`.
  - Limite: GUI verificada offscreen e em Sandbox; sem medição de uso real por usuário.
- **RF-02 — Atendido**
  - Evidência: `inspection_service.py`; `tests/test_detector.py`; relatório JSON.
  - Limite: —
- **RF-03 — Parcial**
  - Evidência: versão por assinatura de cabeçalho comprovada em holdout sintético (PROGRESSO §6).
  - Limite: codepage de entrada e autoria não comprovadas; sem perfis além do OpenEdge 12.2.
- **RF-04 — Atendido**
  - Evidência: `tests/test_corpus.py` (`test_matador_has_twelve_structural_procedure_names`, oráculo com 12 marcadores).
  - Limite: teste exige `referencias/` (pula no CI, roda localmente).
- **RF-05 — Atendido**
  - Evidência: `inspection_service.py` (`inspect_batch`, `cancel_event`, `InspectionProgress`); GUI.
  - Limite: cancelamento só entre fases de uma etapa (PROGRESSO §6, pendente).
- **RF-06 — Atendido**
  - Evidência: `encoding.py`; `tests/test_encoding.py`; `tests/test_assign_decoder.py` (bytes exatos; recusa de caracteres fora de CP850).
  - Limite: —
- **RF-07 — Atendido**
  - Evidência: relatório JSON (`procedure_type_provenance`, `result_class`, `behaviour_evidence`).
  - Limite: confiança é classe, não probabilidade.
- **RF-08 — Atendido (com ressalva)**
  - Evidência: recusa de unidades não provadas (`tests/test_function_gate.py`, recusas nomeadas). O cabeçalho do `.p` mantém `Result: PARTIAL NON-COMPILABLE` (`reconstruction.py:263`) e a marcação documental (`reconstruction.py:265-267`: "reading aid, not verified source-code or functional decompilation"; "Unknown instruction bodies are never fabricated"), além da classificação no JSON (`behaviour_evidence`, `result_class`).
  - Limite: a Etapa 42 retirou da aba `.p` o aviso "não validado" (decisão de 2026-12-01); a classificação permanece no JSON.
- **RF-09 — Parcial**
  - Evidência: layout de registros medido por compilações controladas OpenEdge 12.2 (Etapas 29–44; `PROGRESSO.md` §3).
  - Limite: só OpenEdge 12.2 normal; cada opcode novo exige prova própria.
- **RF-10 — Parcial**
  - Evidência: IF/ELSE, DO, DO TO/BY, DO WHILE, LEAVE/NEXT, REPEAT, CASE, ASSIGN, expressões, RUN interno (`PROGRESSO.md` §3, v5–v7, v12).
  - Limite: FOR EACH não reconstruído (layout não derivado; Etapa 43); RUN externo e dinâmico recusados; sem banco.
- **RF-11 — Parcial**
  - Evidência: `reconstruction.py`; `Result: PARTIAL NON-COMPILABLE`, ou `compilation-validated` quando o OpenEdge é configurado.
  - Limite: só para o subconjunto provado.
- **RF-12 — Parcial**
  - Evidência: `corpus.py` (`index_corpus`, `match_corpus`, `inspect_corpus`); pareamento de 390 `.r` (Etapas 31, 39); integridade de 12.404 arquivos lidos, 0 alterações (Etapa 39).
  - Limite: 12 cópias divergentes sem decisão; 25 oráculos só em compartilhamento de rede fora do produto (PROGRESSO §3).
- **RF-13 — Atendido**
  - Evidência: `openedge.py`; `tests/test_generated_source_validation.py`; opt-in `PROGRESS_R_OPENEDGE_DLC` (Etapas 40, 46).
  - Limite: só OpenEdge 12.2; sem banco de dados.
- **RF-14 — Parcial**
  - Evidência: abas Metadados, Hexdump, Símbolos, Código .p, Evidências, Diferenças (diff binário entre dois `.r`, `gui/main_window.py:681`), Erros (`gui/main_window.py:259-265`).
  - Limite: sem árvore de procedures nem navegação por offset (PROGRESSO §6, pendente).
- **RF-15 — Não atendido**
  - Evidência: um perfil (OpenEdge 12.2, `profiles/*.json`).
  - Limite: sem segundo perfil; sem corpus de outra versão.
- **RF-16 — Atendido**
  - Evidência: `config.py` (`CONFIG_FILE_NAME`, `DEFAULT_OUTPUT_DIRECTORY = C:\`, leitura de `APPDATA`); `tests/test_config.py`.
  - Limite: —

Resumo dos RFs:

- **P0** (RF-01 a RF-08, RF-16): 8 atendidos (RF-08 com ressalva) e 1 parcial (RF-03).
- **P1** (RF-09 a RF-13): 4 parciais (RF-09, RF-10, RF-11, RF-12) e 1 atendido (RF-13).
- **P2** (RF-14, RF-15): 1 parcial (RF-14) e 1 não atendido (RF-15).

## 4. Critérios do MVP (PRD §11)

| Critério | Status | Evidência e limite |
|---|---|---|
| Varredura recursiva de `referencias/` com índice de pares, órfãos, ambiguidades | Parcial | `corpus.py`; pareamento da Etapa 31/39 (ver RF-12) |
| Abrir `matador.r` e detectar os 12 nomes | Atendido | `tests/test_corpus.py`; roda com corpus local |
| SHA-256, offsets, codepages possíveis, estruturas | Atendido (codepage parcial) | Relatório JSON; codepage de entrada não comprovada (RF-03) |
| 20 arquivos consecutivos sem modificar originais; falha isolada | Atendido | Batch do produto; integridade verificada por hash na Etapa 39 (12.404 arquivos, 0 diferenças) |
| Relatórios reproduzíveis; extração de strings nunca marcada como compilável | Atendido | `result_class` no JSON; testes de classe |
| Bytes CP850 e acentos confirmados por teste | Atendido | `tests/test_encoding.py`; `tests/test_function_reconstruction.py` |
| `.exe` inicializável no Windows-alvo | Atendido (Windows 11) | `build_release.ps1`; `--self-test` no CI; Sandbox Windows 11 `pass` |
| Instalador Inno Setup instalável em Windows limpo | Atendido (Windows 11) | Sandbox Windows 11 `pass` (Etapas 46, 47); Windows 10 não testado |
| **Gate de descompilação funcional** | Atendido só no subconjunto | Recompilação e comparação com comportamento em `dvbb01`, `dvcs05b`, `dvcs05c`, `dvpd01t` (PROGRESSO §3, bullet "No subconjunto testado de OpenEdge 12.2"). Não atendido para o programa inteiro. |

### Números do gate

Fonte: PROGRESSO §1, Etapa 40; mesmos valores mantidos na Etapa 45.

- Procedures e funções: 452 procedures e 20 funções decodificadas.
- Comparação: 2.420 SAME e 0 DIFF.
- Unidades `same`: 252 = 28 com lógica observável + 224 sem lógica observável.
- Ressalvas declaradas pelo próprio projeto:
  - 78 `SAME` da regra `local-exit` são vacuosos (sem parâmetros, retorno ou mensagens);
  - APPLY não tem validação comportamental;
  - 146 `pi-trata-state`/`state-changed` são no-op.
- Os 2.420 SAME não são todos validação de comportamento.

## 5. Roadmap (PRD §12) e definição de pronto (PRD §14)

| Fase | Condição do PRD | Status |
|---|---|---|
| 0 — Viabilidade | Evidência de estruturas estáveis além de strings | Atendida (fechamento honesto) |
| 1 — MVP desktop | Testes RF-01 a RF-08 e RF-16 | Atendida com ressalvas |
| 2 — Reconstrução inicial | Casos mínimos recompiláveis | Atendida no subconjunto |
| 3 — Ampliação | Melhorias validadas contra pares independentes | **Não atendida; encerrada** |
| 4 — Produção | Instalador, documentação, diagnóstico, regressão por versão; homologação por usuários e ambiente-alvo | Parcial |

Detalhes por fase:

- Fase 0: blocker nativo registrado (`PROGRESSO.md` §6, `docs/phase-0-closeout.md`).
- Fase 1: Etapa 26 (`PROGRESSO.md` §1; auditoria APROVADO COM RESSALVAS em 2026-11-13; homologação Sandbox Windows 11 `pass`). RF-03 parcial. Windows 10 e assinatura digital pendentes (dependem do usuário).
- Fase 2: 4 casos recompiláveis e comparados.
- Fase 3: decisão da Etapa 45 (2026-12-02).
- Fase 4: instalador, guia de uso, CI e Sandbox entregues. Diagnóstico para suporte pendente. Homologação por usuários e Windows 10 bloqueadas por ação do usuário.

### PRD §14 (definição de pronto)

- Executável e instalador gerados: sim.
- Interface responsiva com lote e configuração persistente: sim, com limite de RF-14.
- Registros reproduzíveis: sim.
- Exportação CP850 segura: sim.
- Transparência sobre o grau de reconstrução: sim (cabeçalhos, `result_class`, relatórios).
- Pacote sem `.gitignore` nem corpus: verificado pelo `verify_release.py` (lista de permissões).
- Alegação de "descompilador": não permitida (ver §1).

Conclusão: o PRD §14 está cumprido na versão de inspetor e reconstrutor parcial. A alegação comercial de descompilação não é permitida.

## 6. Estado do decoder

- Decoder v14 congelado por hash `3DA9AF58…` (PROGRESSO §1, Etapa 37 rodada b). Gate `gate-product-v14`: ver §4.
- Decodifica:
  - FUNCTION e procedures do subconjunto provado (IF/ELSE, DO, loops, ASSIGN, expressões aritméticas, lógicas e de string listadas em `PROGRESSO.md` §3);
  - parâmetros e locais com `INITIAL` restrito;
  - `HANDLE` como equivalente de `WIDGET-HANDLE`;
  - `APPLY evento TO THIS-PROCEDURE` com evento literal (com `:U` quando presente).
- Recusa com motivo nomeado:
  - FOR EACH, FIND com WHERE, buffers, transações;
  - `RUN` externo/dinâmico, referências a widgets e frames estáticos, globais de módulo;
  - `NO-ERROR`, `EXTENT`, atributos de handle fora da lista verificada;
  - multi-APPLY, evento variável e `unsupported statement record`.

## 7. Por que a expansão foi encerrada

Decisão registrada na Etapa 45 (2026-12-02). Motivo: entre as Etapas 34 e 44, cada construção isolada com layout provado ganhou zero ou quase zero procedures.

- Etapa 34 (`0x9D`, objeto `SESSION`/handle): 306 → 306 procedures decodificadas (sem ganho).
- Etapa 35 (escopo global): 0 procedures ganhas; a hipótese de tabela de módulo foi rejeitada no corpus real (32 de 281 arquivos validados).
- Etapa 37 (programas sem tela): 6 procedures completáveis mesmo liberando todos os statements desconhecidos; ganho por construção isolada = 0.
- Etapa 38 (validação observável): das 475 unidades observáveis recusadas, só 104 têm oráculo e só 13 não dependem de banco; teto de ganho sem banco = 3 unidades por construção.
- Etapa 43 (FIND, FOR EACH): FIND sozinho = ganho 0; FOR EACH = `condition handler layout` não derivado.
- Etapa 44 (curva dos tamanhos provados): as 24 procedures do teto com tamanhos provados completam 0; abaixo do limiar de 10 para executar a Fase B.

Bloqueios restantes:

- telas: `0x72`, `0x212f`, objeto estático de frame;
- banco: FOR EACH, FIND com WHERE, `condition handler layout`;
- SYSTEM-DIALOG: tamanho depende das cláusulas.

## 8. Onde retomar (se houver nova fase)

Só com holdout novo e prova por compilação controlada (`PROGRESSO.md` §1, Etapa 45):

1. `0x212f` (atributo de handle; bloqueia 5 procedures de objeto do teto): medir em `.r` real, não em sintético (o sintético não reproduziu o bloqueio).
2. SYSTEM-DIALOG por cláusula: tamanho 88 é 1 caso real; cláusulas mudam o tamanho.
3. FIND com WHERE: 240/288/296 conforme expressão; sem regra.
4. FOR EACH: `condition handler layout`; `0x73`/`0x102f` não confirmados.
5. Não medidos: `0x75`, `0x202f`, `0x56`, `0x24`, `0x0`, `0x4008`.

Tamanhos provados (Etapa 44):

- FIND sem WHERE: 224
- CREATE: 24
- DELETE: 32
- MESSAGE 1 arg: 88
- OUTPUT TO: 112
- OUTPUT CLOSE: 32
- PUT: 64

Validação com banco exige utilitários de banco OpenEdge 12.2 e base de teste fora do repositório (`PROGRESSO.md` §4, Etapa 38, item "(b) validar banco com base de dados de teste"). Sem isso, nenhuma regra com FIND/FOR EACH tem comportamento validado.

## 9. Pendências que dependem do usuário

1. **Teste em Windows 10**
   - O que fazer: instalar o instalador da v0.5.2 em uma máquina Windows 10 limpa e registrar o resultado (mesmo roteiro da homologação Sandbox).
   - O que destrava: declarar suporte a Windows 10 (RF-16, PRD §14, Fase 4).
2. **Assinatura digital**
   - O que fazer: fornecer certificado de assinatura de código; o build (`build_release.ps1`) então assina `.exe` e instalador.
   - O que destrava: remover o aviso de SmartScreen; atender expectativa de distribuição.
3. **Homologação por usuários**
   - O que fazer: usuários reais executam o roteiro de uso (`docs/guia-de-uso.md`) e reportam problemas.
   - O que destrava: Fase 4 (condição "homologação por usuários e ambiente-alvo").
4. **Utilitários de banco OpenEdge 12.2** (opcional)
   - O que fazer: disponibilizar instalação com utilitários de banco e base de teste fora do repo.
   - O que destrava: validação comportamental de FIND/FOR EACH; retomada da expansão de decoder com banco.
5. **Diagnóstico para suporte** (opcional)
   - O que fazer: decidir o formato de relatório depurado.
   - O que destrava: item pendente da Fase 4.

## 10. Como manter e retomar

1. **Regras operacionais:** `AGENTS.md` (escopo e gates em `PRD.md`; estado em `PROGRESSO.md` §1, §3, §4; sem leitura integral dos docs grandes).
2. **Testes:**

   ```
   PYTHONPATH=src python -m unittest discover -s tests -v
   ```

   - Com `QT_QPA_PLATFORM=offscreen` para a GUI.
   - Checagens: `python -m compileall -q src tests packaging` e `git diff --check`.
   - Opt-in OpenEdge: `PROGRESS_R_OPENEDGE_DLC=<DLC>`.
   - Opt-in de evidência: `PROGRESS_R_EVIDENCE_GATE=1`.
3. **Build:**

   ```
   powershell -File packaging\build_release.ps1 -Version <x.y.z>
   ```

   Gera `.exe` e instalador; `verify_release.py` confere allowlist e versão.
4. **Release** (procedimento usado nas v0.2.1 a v0.5.2):
   1. branch `stage/<n>-release-<x.y.z>`;
   2. versão em `pyproject.toml` (fonte única);
   3. build local;
   4. `--self-test`;
   5. homologação Sandbox;
   6. PR → `dev` (merge commit);
   7. PR `dev` → `main` (merge commit);
   8. tag anotada;
   9. publicação da release no GitHub com `SHA256SUMS.txt` (`gh release`).

   Nenhum passo de publicação sem autorização explícita do usuário.
5. **CI** (`.github/workflows/ci.yml`): job `tests` (compileall, suíte, `git diff --check` em PR) e job `build` (artefatos internos, 7 dias, não são release). Actions fixadas por SHA; dependências com hash; Python 3.13.3 nos dois jobs.
6. **Evidências** (manifestos, logs, hashes, relatórios de etapa): pasta `progress-r-evidence` no perfil do usuário, fora do repositório, referenciada em `PROGRESSO.md` e `docs/progresso-historico.md`. `referencias/` é somente leitura e não é versionada.

## 11. Limites declarados

- Testado em Windows 11 (Sandbox, build 26100). Windows 10 não testado.
- Binários não assinados. Build não reprodutível bit a bit (hashes diferentes a cada build).
- OpenEdge 12.2 apenas; sem banco de dados.
- Gate funcional restrito ao subconjunto testado; não é descompilador geral.
- Validação de comportamento de APPLY e handles não existe (PROGRESSO §1, Etapas 37 e 29).
- O corpus de referência não é distribuído com o produto nem com o repositório.

## 12. Glossário

| Termo | Significado |
|---|---|
| PRD | Documento de requisitos do produto (`PRD.md`). Os números `§` referem-se às seções dele. |
| PROGRESSO | Registro de estado e plano do projeto (`PROGRESSO.md`). |
| Etapa (Stage) | Unidade numerada do plano de trabalho, com branch e registro próprios. |
| R-code (`.r`) | Binário compilado do Progress/OpenEdge. É a entrada do produto. |
| `.p` / `.w` | Fontes ABL (pré-compilação). `.w` é a fonte de interface. |
| ABL | Linguagem de programação do Progress/OpenEdge. |
| CP850 | Codificação de caracteres usada na saída `.p`. |
| Decoder | Módulo que interpreta o R-code e recupera a representação do código. Tem versão numerada (ex.: v14). |
| IR | Representação intermediária usada para gerar o `.p`. |
| Gate | Critério de aceite verificável que precisa ser cumprido antes de avançar. |
| SAME / DIFF | Resultado da comparação com o oráculo: SAME = resultado igual; DIFF = resultado diferente. |
| Oráculo | Referência independente (par `.p`/`.w` ou comportamento compilado) usada para validar. |
| Holdout | Conjunto de amostras separado, não usado para ajustar a regra, para testar a generalização. |
| Proveniência | Registro de origem de cada elemento recuperado: offset, regra e confiança. |
| `result_class` | Classe do resultado: metadata, partial/non-compilable, compilable/unvalidated ou compilation-validated. |
| Procedure / FUNCTION | Unidades de código ABL. |
| APPLY | Instrução ABL que dispara um evento em um widget ou handle. |
| FIND / FOR EACH | Instruções ABL de leitura de banco de dados. |
| no-op | Instrução sem efeito. |
| SHA-256 | Hash usado para verificar a integridade de um arquivo. |
| DLC | Diretório de instalação do OpenEdge (variável `PROGRESS_R_OPENEDGE_DLC`). |
| Opt-in | Funcionalidade ou validação ativada somente por configuração explícita. |
| Sandbox | Windows Sandbox: ambiente descartável usado para homologar o instalador. |
| SmartScreen | Filtro do Windows que alerta sobre executáveis sem assinatura. |
| Inno Setup | Ferramenta que gera o instalador. |
| CI | Integração contínua (GitHub Actions). |
| `latest` / pre-release | Marcações de release no GitHub. |
