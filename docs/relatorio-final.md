# Relatório final do projeto — Progress R-Code Decompiler

Data-base: 2026-12-03 (Etapa 50, fechamento; atualizado nas Etapas 51 e 52). Release mais recente: ver `gh release view` ou a página de releases; na preparação da Etapa 52, v0.5.4 (prevista; ver a linha da tabela). Histórico de `dev` e CI: PROGRESSO §1 e `docs/progresso-historico.md`.

Este relatório compara o estado do produto com o PRD (`PRD.md`) e separa o que está provado do que não está. Cada número tem origem indicada (`PROGRESSO.md` §, `docs/progresso-historico.md`, ou teste/release). Quando um item não foi provado, o relatório diz isso.

## 1. Classe do produto (conclusão)

O produto é um **inspetor de R-code com reconstrutor parcial**. Ele:

- inspeciona `.r` de forma estática, sem executar R-code (RF-02, RF-03 parcial);
- recupera nomes e assinaturas de procedures (RF-04);
- gera `.p` em CP850 para um subconjunto de procedures e FUNCTIONS do OpenEdge 12.2, com proveniência e marcação de não compilabilidade (RF-06, RF-07, RF-08, RF-11);
- valida compilação e comportamento apenas no subconjunto testado.

O produto **não é um descompilador geral de `.r` para `.p`**. O gate de "descompilação funcional" do PRD §11 foi atingido somente para o subconjunto de FUNCTION e procedures testadas (ver §4). O PRD §14 proíbe a alegação comercial de "descompilador de `.r` para `.p`" enquanto não houver recuperação funcional comprovada além de strings e assinaturas. Essa alegação não deve ser usada em material de divulgação. O README já afirma "Não é um descompilador geral" (README, seção de limitações).

## 2. Releases publicadas

Fonte: `gh release list` (2026-12-03) e `docs/progresso-historico.md`.

| Versão | Data (UTC) | Estado | Conteúdo principal | Origem |
|---|---|---|---|---|
| v0.1.0 | — | retirada | Pré-release com falsa tradução de `INITIAL` em parâmetro (v5/v6). Removida. | histórico, Etapa 21 e seguintes |
| v0.1.1 | 2026-11-12 | pre-release | Inspetor + reconstrutor parcial; decoder v7; sem procedures. | `gh release list`; histórico |
| v0.2.0 | 2026-11-13 | release | "inspetor + reconstrutor parcial" | `gh release list` |
| v0.2.1 | 2026-11-26 | release | Correção de travamento e usabilidade da GUI. SHA256SUMS com 2 binários. | `gh release list`; histórico (PR #93/#94) |
| v0.3.0 | 2026-11-26 | release | Decoder v11 (HANDLE/COM-HANDLE). Gate v11: 882 SAME, 0 DIFF. | `gh release list`; PROGRESSO §1 Etapa 29 (gate) e 30 (release) |
| v0.4.0 | 2026-11-27 | release | Decoder v13 (306 procedures). Gate v13: 2342 SAME, 0 DIFF. | `gh release list`; PROGRESSO §1 Etapa 36 |
| v0.5.0 | 2026-11-27 | release | Decoder v14 (452 procedures). Gate: 2420 SAME, 0 DIFF. | `gh release list`; PROGRESSO §1 Etapa 40 |
| v0.5.1 | 2026-12-02 | release | Saída mais limpa (aviso "não validado" removido da aba `.p`, mantido no JSON). | `gh release list`; PROGRESSO §1 Etapa 42/45 |
| v0.5.2 | 2026-12-02 13:59Z | `latest`, não pre-release | Versão no `.exe` portátil; guia de uso pt-BR/en; CI de testes e build. | `gh release view v0.5.2`; PROGRESSO §1 Etapa 47 |
| v0.5.3 | 2026-12-03 | `latest`, não pre-release | Relatório final e CI; programa igual à v0.5.2. | `gh release view v0.5.3`; PROGRESSO §1 Etapa 51 |
| v0.5.4 | 2026-12-03 | `latest`, não pre-release (publicação prevista na Etapa 52; se abortar, a linha volta a ser "não publicada") | Ícone do programa no `.exe`, no instalador e na janela; programa igual à v0.5.3. | `gh release view v0.5.4`; PROGRESSO §1 Etapa 52 |

Assets da v0.5.2 (`gh release view v0.5.2`): `progress-r-inspector-setup.exe` (47 888 192 B, sha256 `8c452429366e065697bd79b758488d02541b170319d3f5bc475c23f19e024539`); `progress-r-inspector.exe` (45 995 049 B, sha256 `3550a0ee7223cb8bd5d66d813076d961ba34222d4b68e90556a41c2716e881d3`); `SHA256SUMS.txt`.

Os binários não são assinados (SmartScreen pode avisar). Testes de homologação de instalação: Windows 11 (Sandbox, build 26100), `status: pass` nas releases 0.3.0, 0.4.0, 0.5.0, 0.5.2 e 0.5.3 (PROGRESSO §1, etapas correspondentes; a 0.5.3 na Etapa 51). Windows 10 não foi testado.

## 3. Status dos requisitos funcionais (PRD §6)

Legenda: **atendido** = critério de aceite cumprido com evidência; **parcial** = cumprido em parte, limite descrito; **não atendido** = não implementado; **bloqueado** = depende de ação externa.

| ID | Prio | Requisito (resumo) | Status | Evidência | Limite |
|---|---|---|---|---|---|
| RF-01 | P0 | Adicionar/remover `.r`, pasta, arrastar/soltar; lista com caminho, tamanho, status; entradas inválidas com mensagem | atendido | `gui/main_window.py` (`dragEnterEvent` linha 809, `dropEvent` linha 815); `tests/test_gui_smoke.py`, `tests/test_input_model.py` | GUI verificada offscreen e em Sandbox; sem medição de uso real por usuário |
| RF-02 | P0 | Inspeção estática: SHA-256, cabeçalho em hex, strings, referências, com offsets | atendido | `inspection_service.py`; `tests/test_detector.py`; relatório JSON | — |
| RF-03 | P0 | Versão/família/codepage com evidência, ou `desconhecido` | parcial | Versão por assinatura de cabeçalho comprovada em holdout sintético (PROGRESSO §6) | Codepage de entrada e autoria não comprovadas; sem perfis além do OpenEdge 12.2 |
| RF-04 | P0 | Com `matador.r`, identificar os 12 nomes; tipos não interpretados ficam como estão | atendido | `tests/test_corpus.py` (`test_matador_has_twelve_structural_procedure_names`, oráculo com 12 marcadores) | Teste exige `referencias/` (pula no CI, roda localmente) |
| RF-05 | P0 | Lote e logs: progresso, resultado independente por arquivo, diagnóstico de falha | atendido | `inspection_service.py` (`inspect_batch`, `cancel_event`, `InspectionProgress`); GUI | Cancelamento só entre fases de uma etapa (PROGRESSO §6, pendente) |
| RF-06 | P0 | Exportação em CP850, sem substituição silenciosa | atendido | `encoding.py`; `tests/test_encoding.py`; `tests/test_assign_decoder.py` (bytes exatos; recusa de caracteres fora de CP850) | — |
| RF-07 | P0 | Proveniência: offsets, regra/parser, confiança | atendido | Relatório JSON (`procedure_type_provenance`, `result_class`, `behaviour_evidence`) | Confiança é classe, não probabilidade |
| RF-08 | P0 | Saída honesta: sem ABL não comprovado; trechos indecidíveis sinalizados | atendido, com ressalva | Recusa de unidades não provadas (`tests/test_function_gate.py`, recusas nomeadas). O cabeçalho do `.p` mantém `Result: PARTIAL NON-COMPILABLE` (`reconstruction.py:263`) e a marcação documental (`reconstruction.py:265-267`: "reading aid, not verified source-code or functional decompilation"; "Unknown instruction bodies are never fabricated"), além da classificação no JSON (`behaviour_evidence`, `result_class`) | Etapa 42 retirou da aba `.p` o aviso "não validado" (decisão de 2026-12-01); a classificação permanece no JSON |
| RF-09 | P1 | Parser de segmentos e opcodes por versão, verificável em amostras | parcial | Layout de registros medido por compilações controladas OpenEdge 12.2 (Etapas 29–44; `PROGRESSO.md` §3) | Só OpenEdge 12.2 normal; cada opcode novo exige prova própria |
| RF-10 | P1 | Controle: IF/THEN/ELSE, DO, FOR EACH, ASSIGN, RUN, expressões, com testes por construção | parcial | IF/ELSE, DO, DO TO/BY, DO WHILE, LEAVE/NEXT, REPEAT, CASE, ASSIGN, expressões, RUN interno (`PROGRESSO.md` §3, v5–v7, v12) | FOR EACH não reconstruído (layout não derivado; Etapa 43); RUN externo e dinâmico recusados; sem banco |
| RF-11 | P1 | Gerar `.p` a partir de IR; preservar lógica provada; marcar compilabilidade | parcial | `reconstruction.py`; `Result: PARTIAL NON-COMPILABLE` ou `compilation-validated` quando o OpenEdge é configurado | Só para o subconjunto provado |
| RF-12 | P1 | Indexar `referencias/` recursivamente; pares `.p`/`.w` × `.r`; órfãos, ambiguidades; nunca falsificar com fonte | parcial | `corpus.py` (`index_corpus`, `match_corpus`, `inspect_corpus`); pareamento de 390 `.r` (Etapas 31, 39); integridade de 12 404 arquivos lidos, 0 alterações (Etapa 39) | 12 cópias divergentes sem decisão; 25 oráculos só em compartilhamento de rede fora do produto (PROGRESSO §3) |
| RF-13 | P1 | Validação opcional via OpenEdge em temp configurado; original intocado | atendido | `openedge.py`; `tests/test_generated_source_validation.py`; opt-in `PROGRESS_R_OPENEDGE_DLC` (Etapas 40, 46) | Só OpenEdge 12.2; sem banco de dados |
| RF-14 | P2 | Visualizador: hexdump, segmentos, árvore de procedures, código, diff | parcial | Abas Metadados, Hexdump, Símbolos, Código .p, Evidências, Diferenças (diff binário entre dois `.r`, `gui/main_window.py:681`), Erros (`gui/main_window.py:259-265`) | Sem árvore de procedures nem navegação por offset (PROGRESSO §6, pendente) |
| RF-15 | P2 | Perfis de versões múltiplas, habilitados só com corpus | não atendido | Um perfil (OpenEdge 12.2, `profiles/*.json`) | Sem segundo perfil; sem corpus de outra versão |
| RF-16 | P0 | Config persistente em `%APPDATA%\ProgressRInspector\config.json`; saída padrão `C:\` | atendido | `config.py` (`CONFIG_FILE_NAME`, `DEFAULT_OUTPUT_DIRECTORY = C:\`, leitura de `APPDATA`); `tests/test_config.py` | — |

Resumo dos RFs: P0 (RF-01 a RF-08, RF-16): 8 atendidos (RF-08 com ressalva) e 1 parcial (RF-03). P1 (RF-09 a RF-13): 4 parciais (RF-09, RF-10, RF-11, RF-12) e 1 atendido (RF-13). P2 (RF-14, RF-15): 1 parcial (RF-14) e 1 não atendido (RF-15).

## 4. Critérios do MVP (PRD §11)

| Critério | Status | Evidência e limite |
|---|---|---|
| Varredura recursiva de `referencias/` com índice de pares, órfãos, ambiguidades | parcial | `corpus.py`; pareamento da Etapa 31/39 (ver RF-12) |
| Abrir `matador.r` e detectar os 12 nomes | atendido | `tests/test_corpus.py`; roda com corpus local |
| SHA-256, offsets, codepages possíveis, estruturas | atendido, codepage parcial | Relatório JSON; codepage de entrada não comprovada (RF-03) |
| 20 arquivos consecutivos sem modificar originais; falha isolada | atendido | Batch do produto; integridade verificada por hash na Etapa 39 (12 404 arquivos, 0 diferenças) |
| Relatórios reproduzíveis; extração de strings nunca marcada como compilável | atendido | `result_class` no JSON; testes de classe |
| Bytes CP850 e acentos confirmados por teste | atendido | `tests/test_encoding.py`; `tests/test_function_reconstruction.py` |
| `.exe` inicializável no Windows-alvo | atendido, Windows 11 | `build_release.ps1`; `--self-test` no CI; Sandbox Windows 11 `pass` |
| Instalador Inno Setup instalável em Windows limpo | atendido, Windows 11 | Sandbox Windows 11 `pass` (Etapas 46, 47); Windows 10 não testado |
| **Gate de descompilação funcional** | atendido só no subconjunto | Recompilação e comparação com comportamento em `dvbb01`, `dvcs05b`, `dvcs05c`, `dvpd01t` (PROGRESSO §3, bullet "No subconjunto testado de OpenEdge 12.2"). Não atendido para o programa inteiro. |

Números do gate (PROGRESSO §1, Etapa 40; mesmos valores mantidos na Etapa 45): 452 procedures e 20 funções decodificadas; 2420 SAME e 0 DIFF; 252 unidades `same` = 28 com lógica observável + 224 sem lógica observável. Ressalvas declaradas pelo próprio projeto: 78 `SAME` da regra `local-exit` são vacuosos (sem parâmetros, retorno ou mensagens); APPLY não tem validação comportamental; 146 `pi-trata-state`/`state-changed` são no-op. Os 2420 SAME não são todos validação de comportamento.

## 5. Roadmap (PRD §12) e Definição de pronto (PRD §14)

| Fase | Condição do PRD | Status |
|---|---|---|
| 0 — Viabilidade | Evidência de estruturas estáveis além de strings | atendida com fechamento honesto: blocker nativo registrado (`PROGRESSO.md` §6, `docs/phase-0-closeout.md`) |
| 1 — MVP desktop | Testes RF-01 a RF-08 e RF-16 | atendida com ressalvas: Etapa 26 (`PROGRESSO.md` §1; auditoria APROVADO COM RESSALVAS em 2026-11-13; homologação Sandbox Windows 11 `pass`); RF-03 parcial; Windows 10 e assinatura pendentes (dependem do usuário) |
| 2 — Reconstrução inicial | Casos mínimos recompiláveis | atendida no subconjunto (4 casos recompiláveis e comparados) |
| 3 — Ampliação | Melhorias validadas contra pares independentes | **não atendida; encerrada** por decisão da Etapa 45 (2026-12-02) |
| 4 — Produção | Instalador, documentação, diagnóstico, regressão por versão; homologação por usuários e ambiente-alvo | parcial: instalador, guia de uso, CI e Sandbox entregues; diagnóstico para suporte pendente; homologação por usuários e Windows 10 bloqueadas por ação do usuário |

PRD §14 (pronto): executável e instalador gerados (sim); interface responsiva com lote e configuração persistente (sim, com limite de RF-14); registros reproduzíveis (sim); exportação CP850 segura (sim); transparência sobre o grau de reconstrução (sim: cabeçalhos, `result_class`, relatórios); pacote sem `.gitignore` nem corpus (verificado pelo `verify_release.py`, lista de permissões); alegação de "descompilador" não permitida (ver §1). Conclusão: o PRD §14 está cumprido na versão de inspetor e reconstrutor parcial. A alegação comercial de descompilação não é permitida.

## 6. Estado do decoder

- Decoder v14 (congelado por hash `3DA9AF58…`, `PROGRESSO.md` §1 Etapa 37 rodada b). Gate `gate-product-v14`: ver §4.
- Decodifica: FUNCTION e procedures do subconjunto provado (IF/ELSE, DO, loops, ASSIGN, expressões aritméticas, lógicas e de string listadas em `PROGRESSO.md` §3); parâmetros e locais com `INITIAL` restrito; `HANDLE` como equivalente de `WIDGET-HANDLE`; `APPLY evento TO THIS-PROCEDURE` com evento literal (com `:U` quando presente).
- Recusa com motivo nomeado: FOR EACH, FIND com WHERE, buffers, transações, `RUN` externo/dinâmico, referências a widgets e frames estáticos, globais de módulo, `NO-ERROR`, `EXTENT`, atributos de handle fora da lista verificada, multi-APPLY, evento variável, e `unsupported statement record`.

## 7. Por que a expansão foi encerrada

Decisão registrada na Etapa 45 (2026-12-02). Motivo: entre as Etapas 34 e 44 cada construção isolada com layout provado ganhou zero ou quase zero procedures.

- Etapa 34 (`0x9D`, objeto `SESSION`/handle): 306 → 306 procedures decodificadas (sem ganho).
- Etapa 35 (escopo global): 0 procedures ganhas; a hipótese de tabela de módulo foi rejeitada no corpus real (32 de 281 arquivos validados).
- Etapa 37 (programas sem tela): 6 procedures completáveis mesmo liberando todos os statements desconhecidos; ganho por construção isolada = 0.
- Etapa 38 (validação observável): dos 475 unidades observáveis recusadas, só 104 têm oráculo e só 13 não dependem de banco; teto de ganho sem banco = 3 unidades por construção.
- Etapa 43 (FIND, FOR EACH): FIND sozinho = ganho 0; FOR EACH = `condition handler layout` não derivado.
- Etapa 44 (curva dos tamanhos provados): as 24 procedures do teto com tamanhos provados completam 0; abaixo do limiar de 10 para executar a Fase B.

Bloqueios restantes: telas (`0x72`, `0x212f`, objeto estático de frame), banco (FOR EACH, FIND com WHERE, `condition handler layout`), e SYSTEM-DIALOG (tamanho depende das cláusulas).

## 8. Onde retomar (se houver nova fase)

Só com holdout novo e prova por compilação controlada (`PROGRESSO.md` §1 Etapa 45):

1. `0x212f` (atributo de handle, bloqueia 5 procedures de objeto do teto): medir em `.r` real, não em sintético (o sintético não reproduziu o bloqueio).
2. SYSTEM-DIALOG por cláusula: tamanho 88 é 1 caso real; cláusulas mudam o tamanho.
3. FIND com WHERE: 240/288/296 conforme expressão; sem regra.
4. FOR EACH: `condition handler layout`, `0x73`/`0x102f` não confirmados.
5. Não medidos: `0x75`, `0x202f`, `0x56`, `0x24`, `0x0`, `0x4008`.

Tamanhos provados (Etapa 44): FIND sem WHERE 224; CREATE 24; DELETE 32; MESSAGE 1 arg 88; OUTPUT TO 112; OUTPUT CLOSE 32; PUT 64.

Validação com banco exige utilitários de banco OpenEdge 12.2 e base de teste fora do repositório (PROGRESSO §4, Etapa 38, item "(b) validar banco com base de dados de teste"). Sem isso, nenhuma regra com FIND/FOR EACH tem comportamento validado.

## 9. Pendências que dependem do usuário

| Pendência | O que fazer | O que destrava |
|---|---|---|
| Teste em Windows 10 | Instalar o instalador da v0.5.2 em uma máquina Windows 10 limpa e registrar o resultado (mesmo roteiro da homologação Sandbox) | Declarar suporte a Windows 10 (RF-16, PRD §14, Fase 4) |
| Assinatura digital | Fornecer certificado de assinatura de código; o build (`build_release.ps1`) então assina `.exe` e instalador | Remover aviso de SmartScreen; atender expectativa de distribuição |
| Homologação por usuários | Usuários reais executam o roteiro de uso (`docs/guia-de-uso.md`) e reportam problemas | Fase 4 (condição "homologação por usuários e ambiente-alvo") |
| Utilitários de banco OpenEdge 12.2 (opcional) | Disponibilizar instalação com utilitários de banco e base de teste fora do repo | Validação comportamental de FIND/FOR EACH; retomada da expansão de decoder com banco |
| Diagnóstico para suporte (opcional) | Decidir o formato de relatório depurado | Item pendente da Fase 4 |

## 10. Como manter e retomar

- Regras operacionais: `AGENTS.md` (escopo e gates em `PRD.md`; estado em `PROGRESSO.md` §1, §3, §4; sem leitura integral dos docs grandes).
- Testes: `PYTHONPATH=src python -m unittest discover -s tests -v` com `QT_QPA_PLATFORM=offscreen` para a GUI. Checagens: `python -m compileall -q src tests packaging` e `git diff --check`. Opt-in OpenEdge: `PROGRESS_R_OPENEDGE_DLC=<DLC>`; opt-in de evidência: `PROGRESS_R_EVIDENCE_GATE=1`.
- Build: `powershell -File packaging\build_release.ps1 -Version <x.y.z>` (gera `.exe` e instalador; `verify_release.py` confere allowlist e versão).
- Release (procedimento usado nas v0.2.1 a v0.5.2): branch `stage/<n>-release-<x.y.z>`; versão em `pyproject.toml` (fonte única); build local; `--self-test`; homologação Sandbox; PR → `dev` (merge commit); PR `dev` → `main` (merge commit); tag anotada; publicação da release no GitHub com `SHA256SUMS.txt` (`gh release`). Nenhum passo de publicação sem autorização explícita do usuário.
- CI (`.github/workflows/ci.yml`): job `tests` (compileall, suíte, `git diff --check` em PR) e job `build` (artefatos internos, 7 dias, não são release). Actions fixadas por SHA; dependências com hash; Python 3.13.3 nos dois jobs.
- Evidências (manifestos, logs, hashes, relatórios de etapa): pasta `progress-r-evidence` no perfil do usuário, fora do repositório, referenciada em `PROGRESSO.md` e `docs/progresso-historico.md`. `referencias/` é somente leitura e não é versionada.

## 11. Limites declarados

- Testado em Windows 11 (Sandbox, build 26100). Windows 10 não testado.
- Binários não assinados. Build não reprodutível bit a bit (hashes diferentes a cada build).
- OpenEdge 12.2 apenas; sem banco de dados.
- Gate funcional restrito ao subconjunto testado; não é descompilador geral.
- Validação de comportamento de APPLY e handles não existe (PROGRESSO §1, Etapas 37 e 29).
- O corpus de referência não é distribuído com o produto nem com o repositório.
