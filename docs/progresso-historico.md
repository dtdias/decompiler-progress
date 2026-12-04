# Progresso — histórico de sessões

## 2026-12-04 — stage/55-readable-output — `.p` limpo + `.textos.txt` + formatador ABL (Fase 1, sem commit)

- Origem: usuário gerou relatório de `cp0416rp.r` (amostra local, só leitura): `.p` de 6.505 linhas, 3 procedures `BODY NOT RECOVERED` e 2.150 candidatos de texto em 3 linhas cada; achou ilegível. Decisão do usuário: `.p` limpo + arquivo de textos separado + formatador ABL do código recuperado; destino `dev`, sem `main`, sem release.
- `.p`: sem lista de candidatos; cabeçalho, `Result`, procedures e a linha `TEXT CANDIDATES: N extracted to the companion .textos.txt file`. Escritor, política de conflito (`fail`/`suffix`) e CP850 estrito iguais aos do `.p`.
- `<nome>.textos.txt` (`text_candidates.py`): cabeçalho (origem, SHA-256 do `.r`, total, aviso de texto extraído, não é código, ordem não indica fluxo, classificação heurística declarada); grupos "Textos com espaços (rótulos, mensagens)", "Listas de nomes (campos/tabelas, colados no R-code)", "Caminhos e nomes de arquivo", "Fragmentos curtos (até 5 caracteres)" e "Outros (sequências não classificadas)"; linha por texto `offset  texto`. Regras de classificação fixas, na ordem: caminho, fragmento (≤5), com espaço, lista de nomes, outros. Nomes colados não são separados. Caractere fora de CP850: escape `\uXXXX`, `raw_hex` na linha e aviso no JSON.
- Proveniência: o JSON já tinha, para cada candidato, `offset`, `end_offset`, `encoding`, `confidence`, `raw_hex` (via `asdict(TextEvidence)` em `r_code.py`, sem limite por padrão). Provado por teste (`tests/test_text_candidates.py::test_json_keeps_every_candidate_with_full_provenance`): lista do JSON igual à extração, e `data[offset:end_offset] == raw_hex` para todos.
- JSON: `reconstruction.text_candidates_path` (nome relativo ao relatório, para o relatório ser reprodutível entre pastas), `text_candidates_sha256`, `text_candidates_count`, `text_candidates_groups`, `text_candidates_escaped_count`.
- Formatador (`abl_format.py`): 4 espaços por nível; `DO:`, `REPEAT:`, `FOR ...:`, `PROCEDURE`/`FUNCTION` com `END`; `CASE`/`WHEN`/`OTHERWISE`/`END CASE.`; `IF ... THEN`, `ELSE IF ... THEN` e `ELSE` com uma instrução indentada (ELSE IF antes tratado como linha simples; corrigido nesta revisão, com `ElseIfTests`); `IF ... THEN DO:` e `ELSE DO:` unidos na mesma linha. Aplicado só na montagem do `.p`. Decoder (`function_decoder.py`), render e regra v14 não mudam (`git diff --quiet` confirmado); gate de comportamento compila o render, não o `.p`. Recusa (comentário, string sem fechamento, fechador sem bloco, bloco aberto, `WHEN` fora de `CASE`) mantém o texto original e registra aviso.
- Consumidores: CLI, `InspectionService` (`InspectionResult.text_path`), GUI (log; exportação grava `<nome>.textos.txt` ao lado do JSON, recusa sobrescrever), self-test (verifica CP850, cabeçalho, nome e hash no JSON; payload `text_candidates`), `packaging/sandbox/homologate.ps1` (confere `*.textos.txt` e hash) e `packaging/homologation_report.py` (exige `text_candidates`).
- Testes: `tests/test_abl_format.py` (saída exata, equivalência de não-whitespace e literais, aspas dobradas, recusas, formatação dentro do `.p`), `tests/test_text_candidates.py` (regras de classificação, layout CP850, `.p` sem lista, proveniência byte a byte, SHA compartilhado, conflito `fail` e `suffix`), ajustes em `test_reconstruction`, `test_phase1_acceptance` (reprodutibilidade inclui `.textos.txt`), `test_homologation`, `test_gui_smoke` (exportação).
- Verificações: suíte padrão `Ran 738 tests in 155.791s`, `OK (skipped=23)`; `compileall` exit 0; `git diff --check` exit 0; grep de rede em `src`/`tests`/`packaging`: nenhum; corpus `referencias/` (445 `.r`, só bytes): 0 erros, 472 unidades formatadas (= decodificadas), 0 recusadas, 418.806 candidatos, 146 escapados; gate `gate-product-v14` reexecutado: `calls` SAME 2420 / DIFF 0 / SAME-ERROR 0, `behaviours` same 252 / no-oracle 218 / dependency-not-decoded 2, `compiled` 164, 4097 unidades idênticas em status/motivo/offset/oráculo ao baseline. Diferença por arquivo: só `compilation/r_code_sha256` (164), com `reconstructed_p_sha256` e tamanho iguais; duas execuções do mesmo código deram SHAs diferentes (`f1e03e5e…`, `56094559…`), logo o `.r` compilado não é reprodutível byte a byte entre execuções (variação do compilador, não do código). Opt-in `Ran 738 tests in 407.443s`, `OK (skipped=1)` (estado final, após a correção de ELSE IF). Build `build_release.ps1` exit 0 (`Product version verified ... = 0.5.4`); `--self-test` local `pass`; Sandbox `Homologation passed` (6/6; instalador sha256 `1106920fd75f1a81929aba523503796a0135743d4cc4f4babaad31ddc17b6239`). Evidências: `C:\Users\daniel_trajano\Documents\progress-r-evidence\stage55-readable-output\`.
- Validação do texto formatado (ressalva do supervisor): gate com `format_abl` aplicado na fronteira do decoder, só no processo do script (produto inalterado), mesmo DLC122, WRKDIR próprio `C:\temp\oe-gate55-fmt-wrk`: `calls` SAME 2420 / DIFF 0 / SAME-ERROR 0; `behaviours` e `compilations` iguais; 4097 unidades com status, motivo, offset e oráculo idênticos; formatados 472, recusados 0. Campos que mudam, esperados ou não reprodutíveis: `abl` 472, `reconstructed_p_sha256` 164, `harness_sha256` 252, `r_code_sha256` 164, `r_code_size` em 4 arquivos (binário compilado muda de tamanho; compila; sem DIFF). Script e resumo em `stage55-readable-output\gate-v55-formatted*`.
- Demonstração (antes/depois): `cp0416rp.p` 6.505 → 42 linhas; `dvac01a.p` 2.730 → 72 linhas; `.textos.txt` de `cp0416rp` com 2.170 linhas (2.150 textos, CP850 ida e volta OK).
- Limites: formatador não cobre o caminho ASSIGN-family (`assign_generator.py`); grupos heurísticos; `.p` segue `PARTIAL NON-COMPILABLE`; sem bump de versão; sem commit/PR nesta fase.
- Pendências: veredito do supervisor; depois, commit, push, PR para `dev` e CI.

## 2026-12-03 — stage/53-report-readability — relatório final reorganizado para leitura humana (registro pendente, feito na Etapa 55)

- Commits `1c0f63a docs(report): reorganize final report for readability` e `acd8811 docs(report): mark v0.5.4 published and refine glossary`; PR #122 `stage/53-report-readability` → `dev` (merge commit `8648d62`); PR #123 (merge commit `7d249d8`).
- Sem mudança de código do produto, sem release.

## 2026-12-04 — stage/54-download-button — registro pendente (feito na Etapa 55)

- `05538e9 docs(readme): highlight installer download button`: `README.md` e `README.en.md` (+28/−4) com o botão de download do instalador em destaque. Sem código do produto, sem release.
- PR #124 `stage/54-download-button` → `dev` (merge commit `15ede50`); PR #125 de `dev` (merge commit `8c45d6a`, `dev` = `main` neste estado).

## 2026-12-03 — stage/52-app-icon — ícone do aplicativo + preparação da v0.5.4

- Ícone (quadrado arredondado azul-petróleo, documento branco com `</>`, lupa âmbar) aplicado ao `.exe` (PyInstaller `icon=`), ao instalador (`SetupIconFile`, `UninstallDisplayIcon`) e à janela Qt (`gui/app_icon.py`). Fonte editável: `packaging/icon/progress-r-inspector-icon.vectorcraft`; exportação `packaging/icon/progress-r-inspector-icon.svg`.
- `packaging/make_icon.py` (stdlib) gera o `.ico` multi-resolução (16, 24, 32, 48, 64, 128, 256) a partir dos PNGs; versionados `packaging/icon/progress-r-inspector.ico` e a cópia em `src/progress_decompiler/assets/`. Testes em `tests/test_app_icon.py`.
- `verify_release.py` e spec: allowlist mínima com o `.ico`; `pyproject.toml` package-data `assets/*.ico`.
- Versão 0.5.4 (`pyproject.toml`, `installer.iss` fallback, texto "Sobre"); READMEs (badge, seção Ícone, seção Release 0.5.4); `docs/relatorio-final.md` e `docs/final-report.md` (linha v0.5.4 com publicação prevista nesta etapa); PROGRESSO §1 Etapa 52.
- Verificações (logs brutos e manifesto em `progress-r-evidence\stage52-icon\` e `release-0.5.4\`): suíte padrão `Ran 720 tests in 131.891s`, `OK (skipped=23)`; compileall exit 0; `git diff --check` exit 0; build local exit 0; exe e setup com ícone verificado por `RT_GROUP_ICON`/`RT_ICON` (bytes idênticos aos PNGs); `--self-test` `status pass`; Sandbox `status: pass` no instalador 0.5.4.

## 2026-12-03 — stage/51-release-0.5.3 — release v0.5.3 (publicada: PR #118 → `dev`, PR `dev` → `main`, tag `v0.5.3`, release `latest`, não prerelease)

- Produto igual à 0.5.2: só a versão mudou (`pyproject.toml` 0.5.3 como fonte única; `packaging/installer.iss` `AppVersion` 0.5.3; `gui/main_window.py` texto "Sobre" com `v0.5.3`). Teste `test_gui_about_text_uses_pyproject_version` confere o texto contra o pyproject.
- Docs: READMEs (badge, comando `build_release.ps1 -Version 0.5.3`, suíte, seção Release 0.5.3 com o link do relatório final); `docs/relatorio-final.md` e `docs/final-report.md` com a linha `v0.5.3` (publicada na Etapa 51) (após a publicação, `latest` = v0.5.3); PROGRESSO §1 Etapa 51.
- Verificações (logs brutos e manifesto em `C:\Users\daniel_trajano\Documents\progress-r-evidence\release-0.5.3\`): suíte padrão `Ran 712 tests in 155.863s`, `OK (skipped=23)`; opt-in `Ran 712 tests in 342.949s`, `OK (skipped=1)`; `compileall` exit 0; `git diff --check` exit 0; grep de imports de rede em `src`, `tests`, `packaging`: sem imports (só o nome de variável `requests` em `inspection_service.py`).
- Build local: `build_release.ps1 -Python ... -Iscc C:\PROGRA~2\INNOSE~1\ISCC.exe` exit 0; `Product version verified ... = 0.5.3`; setup `Successful compile`, Inno Setup 6.5.4. Versões lidas do `VersionInfo`: exe FileVersion/ProductVersion `0.5.3`; setup ProductVersion `0.5.3`.
- Assets (`release-0.5.3\assets\`): setup 47 886 314 B sha256 `d1d46c398e71068696bfff8bfa918ee7ac3dbec9bb6368ee09a6387393fcd064`; exe 45 993 507 B sha256 `8cf72a7925d8ef297eea21fadcdc913311efe2dde2346267b76345723c9f1dd2`; `SHA256SUMS.txt` no formato da v0.5.2 (`<sha>  <nome>`).
- Smoke: `--self-test` do exe (`assets\progress-r-inspector.exe`) `status pass`, `result_class metadata`, `source_encoding cp850`; CLI `python -m progress_decompiler.cli --r-code referencias\dvac01a.r`: exit 0, `.p` de 115 071 B, CP850 estrito, sem `BEHAVIOUR`/`unvalidated`, `Result: PARTIAL NON-COMPILABLE`.
- Homologação Windows Sandbox do instalador (`packaging\sandbox\Invoke-Homologation.ps1`, timeout 1 500 000 ms): exit 0, `status: pass`, Windows 11 Enterprise build 26100, `python_on_path: false`; `wsb list --raw` com `WindowsSandboxEnvironments: []` antes e depois.
- Incidente de execução (sem efeito no repo): a primeira chamada da suíte passou `-p "test_*.py"` com aspas literais e rodou `Ran 0 tests` (exit 5); reexecutada com `-p test_*.py`. O log da primeira tentativa foi sobrescrito (a tentativa de renomeá-lo falhou); ficou registrado no manifesto.
- Pendências: as da 0.5.2 (Windows 10, assinatura digital, homologação por usuários). Publicação feita após supervisor `APROVADO COM RESSALVAS` e autorização do usuário.

## 2026-12-03 — stage/50-closeout — relatório final do projeto (fechamento; só docs)

- Relatório: `docs/relatorio-final.md` (pt-BR) e `docs/final-report.md` (en). Compara o produto com PRD §6, §11, §12 e §14, com status, evidência e limite por item; origem de cada número em PROGRESSO §1/§3/§4, histórico, testes e `gh release list`.
- Classe final: inspetor com reconstrutor parcial. Gate de descompilação funcional (PRD §11) atingido só no subconjunto testado (`dvbb01`, `dvcs05b`, `dvcs05c`, `dvpd01t`). Alegação de "descompilador" não permitida (PRD §14).
- Releases conferidas com `gh release list`: v0.1.1 (pre-release, 2026-11-12), v0.2.0 (2026-11-13), v0.2.1 (2026-11-26), v0.3.0 (2026-11-26), v0.4.0 (2026-11-27), v0.5.0 (2026-11-27), v0.5.1 (2026-12-02), v0.5.2 (`latest`, 2026-12-02 13:59Z). v0.1.0 foi retirada (falsa tradução).
- Etapa 49 fechada: PR #115 aprovado pelo supervisor com ressalvas; resíduo final do exe CI corrigido nos números (118 928 bytes; run `47096126333`); PR mesclado em `dev` (merge commit `1acd2f9`), branch local e remota apagadas.
- Pendências que dependem do usuário: teste em Windows 10; assinatura digital; homologação por usuários; utilitários de banco OpenEdge 12.2 (opcional).

## 2026-12-03 — stage/49-ci-hardening — atribuição do exe do CI, actions por SHA, hashes pip (PR #115 aberto, sem merge)

- Escopo: pendências R2 e R4 da Etapa 48 (§4 do PROGRESSO). Sem mudança de código do produto; sem release; sem merge.
- Commits da branch (ordem): `e8acd73 ci: pin actions by SHA and hash-lock CI dependencies`; `a4eb347 ci: keep OpenSSL DLLs from runner PATH out of the build`; `f141992 ci: pin CI Python to 3.13.3 (same as local build)`; e o commit de docs (ver PR #115).
- Atribuição (evidência em `stage49-ci-hardening\`: `pyi_toc.log`, `pyi_diff.log`, `inspect_ssl3.log`, `analyze_B2.log`, `analyze_C.log`, `qt_ssl_probe.out`, `grep_qt_ssl.out`):
  - exe CI `dev` (run `46909646451`, sha256 `1ff06e0c8e65c25d45f5807c44d195cc65d251e968bafbc5afc49b614177a2c0`, 49 096 978 bytes) × exe local (`738f950a2ffcfef185f24e632c9fd79bf43a31c1d42b71f4929c09b8f5ba2483`, 45 994 294 bytes).
  - Diferença por entrada (PyInstaller `CArchiveReader`): `libcrypto-3-x64.dll` (CI only, OpenSSL 3.5.9) e `libssl-3-x64.dll` (CI only) somam ~2,65 MB comprimidos; `libcrypto-3.dll` 3.0.16 → 3.5.9 (+0,23 MB clen); `python313.dll` 3.13.3 → 3.13.17; `VCRUNTIME140.dll` 14.42 → 14.51; `ucrtbase.dll` e `api-ms-win-*` do SO do runner.
  - Origem das DLLs OpenSSL: `PATH` do runner (step de diagnóstico do run `47093160995`, `analyze_B2.log`): `C:\Program Files\MySQL\MySQL Server 8.4\bin`, `C:\Program Files\OpenSSL\bin` (3.6.5), `Microsoft Service Fabric`, `C:\Program Files\Git\ucrt64\bin`, `c:\tools\php`, `AWSCLIV2`. Qt no runner expõe backend `openssl` (`['cert-only','openssl','schannel']`); no local só `schannel` (`qt_ssl_probe.out`). O hook PySide6 QtNetwork do PyInstaller coleta essas DLLs quando o backend existe.
  - Correção 1 (branch, run `47093160995`): build remove do `PATH` as entradas que contêm `libcrypto/libssl` (`-x64` ou não); exe 46 443 156 bytes.
  - Correção 2 (run `47094241755`): `python-version: "3.13.3"` nos dois jobs; exe 46 112 882 bytes (run `47094241755`, 46 112 882 B). Resíduo final no run `47096126333` (head `0349596`): 46 113 222 B, diferença 118 928 B (0,26%), em `ucrtbase.dll` e `api-ms-win-*` no TOC; atribuição ao SO do runner não provada. Não corrigido.
  - Decisão: Python 3.13.3 no CI (igual ao local). Custo: patch de segurança 3.13.3 no CI de teste.
- Actions: `actions/checkout@11d5960a326750d5838078e36cf38b85af677262` (v4), `actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065` (v5), `actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02` (v4). Resolvido por `gh api repos/.../git/ref/tags/<tag>` (tags leves).
- Hashes: `packaging/build-requirements.txt` (13 wheels, `win_amd64`/cp313, sha256 em `wheel-hashes.json`, 13/13 conferidos com o JSON do PyPI) e `packaging/test-requirements.txt` (PySide6 6.9.0, Addons, Essentials, shiboken6). Download só com `pip download` para pasta temporária; nada instalado na máquina local.
- Incidente (sem efeito no repo): variável `%EV%` não expandida em comando `cmd` criou pasta literal `%EV%` dentro do repo (conteúdo: 3 logs e a pasta `ci-dev-46909646451` com 3 arquivos; todos movidos); conteúdo movido para a pasta de evidência por `fix_mishap.py` e pasta removida; `git status` limpo depois. Regra adotada: caminhos absolutos sempre.
- Graphify: `graphify query` e `graphify explain` sem resultado para os termos testados (`No matching nodes found`); navegação feita com grep/glob. `graphify-out/` anterior a `dev` (report 02/12); não atualizado (`graphify update` não executado).
- Verificações locais: `Ran 712 tests in 144.882s`, `OK (skipped=23)` (suíte padrão); compileall exit 0; `git diff --check` exit 0; grep de rede: 0 ocorrências em `src`, `tests`, `packaging`.
- CI (PR #115): runs `47093160995` (head `a4eb347`) e `47094241755` (head `f141992`): success nos dois jobs; `Ran 712 tests`, `OK (skipped=51)`; self-test `status=pass result_class=metadata source_encoding=cp850`.

## 2026-12-02 — stage/48-ci-build — CI gera instalador e exe portátil como artefatos internos (PR #114 mesclado em `dev`, merge commit)

- Fase 2 (após supervisor `APROVADO COM RESSALVAS` no PR #114; autorização do usuário para ajustes, push, merge em `dev` e limpeza de branch; sem dev→main, sem tag, sem release):
  - Decisão de runner: `runs-on: windows-2025` nos dois jobs (`tests` e `build`), no lugar de `windows-latest`. Motivo: o label `latest` muda sob o build; com `windows-2025` a versão da imagem continua registrada no log de cada run. Commit `ci: pin windows runner image`.
  - Ressalva R2 registrada em §4 do PROGRESSO: exe do CI ~3 MB maior que o local; causa não identificada (suspeitas: Python 3.13.17 × 3.13.3, pywin32/numpy, imagem). Artefato do CI não é release.
  - Ressalva R4 registrada em §4 (não implementada): pin de hash dos requisitos de build e pin das actions por SHA de commit.
  - Docs de README (PT e EN): frase antiga "build e instalador não rodam no CI" removida da seção da release 0.5.2 e substituída pelo papel dos artefatos do CI (teste interno, 7 dias, não assinados, hashes diferentes do local, release manual). Grep de `não rodam no CI` e `do not run in CI`: nenhuma ocorrência restante nos READMEs. Ocorrências de `windows-latest` que sobram são registros históricos das Etapas 46 e 48 (primeira rodada), não instruções.
- Branch `stage/48-ci-build` a partir de `dev` 101763e. Commits, em ordem: `docs(progress): record v0.5.2 publication` (a197eb1); `build(ci): build portable exe and installer on windows CI` (b101eda); `fix(ci): pin setuptools for PyInstaller build job` (dc9b8df); `build(ci): pin packaging and log frozen build env` (e2761cc); `fix(ci): drop misleading Inno file version log line` (68eb5fc); e o commit de registro desta etapa.
- Pendência da 47 fechada: a entrada da Etapa 47 registra a publicação (PR #112 → `dev` mesclado 13:56:36Z; PR #113 `dev` → `main` mesclado 13:58:58Z; tag `v0.5.2`; release `latest`, não prerelease, publicada 13:59:31Z).
- CI (`.github/workflows/ci.yml`): job `build` com `needs: tests`, `windows-latest`, Python 3.13, `permissions: contents: read`, concorrência por ref, sem segredos e sem publicação. Passos: `pip install -r packaging/build-requirements.txt`; localização do `ISCC.exe` da imagem; `packaging/build_release.ps1 -Python python -Iscc <ISCC>` (sem alteração no script); `verify_release.py --artifact ... --product-exe ...`; `--self-test` do exe numa entrada sintética ASCII criada em `RUNNER_TEMP` (não é R-code; `referencias/` não entra); `SHA256SUMS.txt` no formato da release (`<sha256 minúsculo>  <nome>`); upload `progress-r-inspector-ci-<github.sha>`, `retention-days: 7`.
- `packaging/build-requirements.txt`: versões do build local da 0.5.2 (lidas de `pip list`): PyInstaller 6.13.0, pyinstaller-hooks-contrib 2025.4, PySide6 6.9.0 (+ Addons, Essentials), shiboken6 6.9.0, altgraph 0.17.4, pefile 2023.2.7, pywin32 312, pywin32-ctypes 0.2.3, numpy 2.4.6, packaging 25.0, setuptools 80.3.1.
- Falha corrigida: run `46899237228` (head `b101eda`) passou em `Tests` e falhou em `Build`: `ModuleNotFoundError: No module named 'pkg_resources'` ao importar `altgraph` pelo PyInstaller (venv limpo sem setuptools). Correção: `setuptools==80.3.1` (versão do build local). Sem o pin, a instalação no runner resolveu `packaging-26.4` (local: 25.0); pinado em 25.0.
- Runs de CI: `46899843002` (head `dc9b8df`): success (Tests 1m34s; Build 1m41s). `46901135684` (head `e2761cc`): success (Tests `Ran 712 tests in 41.883s`; Build). **Final (head `68eb5fc`): run `46906351946`, success; Tests `Ran 712 tests in 35.943s`, `OK (skipped=51)`; Build success; self-test `status: pass`, `result_class: metadata`, `source_encoding: cp850`.** Skips 51 = 23 locais + 1 `test_phase1_acceptance` + 21 de corpus + 6 de evidência retida (mesma composição da Etapa 46).
- Versões: runner `windows-2025-vs2026`, image `20261123.321.1`, Windows Server 2025 10.0.26100. CI: Python 3.13.17; PyInstaller 6.13.0; PySide6 6.9.0; shiboken6 6.9.0; Inno Setup 6.7.1 (`Compiler engine version` impresso pelo ISCC; o `FileVersion` do `ISCC.exe` no runner é `0.0.0.0`, por isso o log não o usa). Local: Python 3.13.3; PyInstaller 6.13.0; PySide6 6.9.0; Inno Setup 6.5.4 (`C:\PROGRA~2\INNOSE~1\ISCC.exe`). `pip freeze` dos 13 pins do CI igual ao local (comparação por `compare_freeze.py`; o ambiente local tem outros 198 pacotes que não entram no build por `pathex`).
- Artefatos e hashes (SHA-256 recalculados com `sha256sums.py` após `gh run download`):

| Origem | `progress-r-inspector.exe` | `progress-r-inspector-setup.exe` |
|---|---|---|
| Release v0.5.2 (asset, `SHA256SUMS.txt`) | `3550a0ee7223cb8bd5d66d813076d961ba34222d4b68e90556a41c2716e881d3` | `8c452429366e065697bd79b758488d02541b170319d3f5bc475c23f19e024539` |
| Local, build 1 (baseline, 45993802 bytes) | `3322dff79dbe4dc9679a730e153d4c57c85d94ea549c577da2344bc6893b643d` | `4fcb22c9de1253d97575a27162a5857d862e880c0f8939841beba3169d367746` (47887795 bytes) |
| Local, build 2 (repetição, 45994294 bytes) | `738f950a2ffcfef185f24e632c9fd79bf43a31c1d42b71f4929c09b8f5ba2483` | `7cf001e5984224f2b5fc96f1659795f24589c72f3968f00b8030b74c42934dd3` (47887885 bytes) |
| CI run `46906351946` (final, 49096572 bytes) | `6680964baa07ea46b73c2a962e9aaf0e0b4e2fbcc1d3bd42d95d427b4e505d10` | `73f00b4b7cb26f0ae159ab7a45c87a9b8c2f43a1b10aed6d3cdf033bf3bdbc3f` (51014461 bytes) |
| CI run `46901135684` (49096604 bytes) | `3975174eef4c4e2f4a032fb25eabb4cd581ab747572550a3af03cdb6b1ffb3e1` | `971201648176f93ff4aee9399a2278b9421f7ea6ec139a367686180f1d3c6b67` (51013981 bytes) |
| CI run `46899843002` (49096696 bytes) | `fafe842920b7d56587553f369ea5e8ca5ad86f662a7de2d0d147079ded3293b8` | `1a95e417b339d4b7eab71aa48b823e42f09b6cda40fd0a962c38395c9a0487f3` (51013963 bytes) |

- Comparação: versões de PyInstaller, PySide6, shiboken6 e dos demais pins iguais. Binários não batem com nenhum outro build: o mesmo código gerou 3 SHA no CI e 2 no local (não reprodutível). O exe do CI tem ~3,1 MB a mais que o local (49,1 MB × 46,0 MB); causa não identificada: diferenças possíveis (Python 3.13.17 × 3.13.3, ambiente) não testadas, porque não instalei nada na máquina local. Não atribuí causa.
- Verificações locais: suíte padrão `Ran 712 tests in 134.169s`, `OK (skipped=23)`; `compileall -q src tests packaging` exit 0; `git diff --check origin/dev...HEAD` exit 0; grep de imports de rede (`urllib|socket|requests|http|httpx|ftplib|smtplib|ssl`) em `*.py`: sem ocorrências; `build_release.ps1` exit 0 nas duas execuções (`Release manifest verified`, `Product version verified ... = 0.5.2`, `Successful compile`). Logs e manifesto em `C:\Users\daniel_trajano\Documents\progress-r-evidence\stage48-ci-build\`.
- Limites: artefatos internos, não assinados; release continua manual após auditoria; self-test com entrada sintética ASCII prova o pipeline (`metadata`), não a decodificação; sem Windows 11 Sandbox nesta etapa; UPX não aparece nos logs (local nem CI), não verificado se foi usado.

## 2026-12-02 — stage/47-release-0.5.2 — release v0.5.2 (publicada: PR #112 → `dev`, PR #113 `dev` → `main`, tag `v0.5.2`, release `latest`, não prerelease)

- Publicação (2026-12-02, após supervisor `APROVADO COM RESSALVAS` e autorização do usuário): PR #112 `stage/47-release-0.5.2` → `dev` mesclado em 13:56:36Z; PR #113 `dev` → `main` ("release: v0.5.2 (Etapas 46 e 47)") mesclado em 13:58:58Z; tag anotada `v0.5.2` em `origin` (objeto da tag `79f35cb`); GitHub release `v0.5.2` publicada em 13:59:31Z, `Latest`, não prerelease. Verificado com `gh pr list`, `gh release list` e `git ls-remote --tags origin v0.5.2`.
- Branch `stage/47-release-0.5.2` a partir de `dev` 6f9d593 (PR #111 mesclado). Versão 0.5.2 em `pyproject.toml` (fonte única), `packaging/installer.iss` (fallback `AppVersion`, exigido por `verify_release.py`) e `src/progress_decompiler/gui/main_window.py` (texto "Sobre"; teste `test_gui_about_text_uses_pyproject_version` novo). `build_release.ps1` não tem literal de versão.
- Decoder v14 e `gate-product-v14` inalterados; métricas iguais à 0.5.1 (452 procedures + 20 funções; 2420 SAME, 0 DIFF; 252 `same` = 28 + 224).
- Verificações: suíte padrão `Ran 712 tests in 128.787s`, `OK (skipped=23)`; opt-in (`PROGRESS_R_EVIDENCE_GATE=1`, `PROGRESS_R_OPENEDGE_DLC=C:\Progress\DLC122`) `Ran 712 tests in 342.060s`, `OK (skipped=1)`; `compileall` exit 0; `build_release.ps1` exit 0 com `Product version verified ... = 0.5.2`; `FileVersion`/`ProductVersion` do `progress-r-inspector.exe` = `0.5.2`; `ProductVersion` do setup = `0.5.2`; smoke: `--self-test` `pass`, CLI em `referencias/dvac01a.r` exit 0 (`.p` CP850 estrito, sem `BEHAVIOUR`/`unvalidated`); homologação Windows Sandbox `status: pass`, `wsb list --raw` vazio antes e depois.
- Evidência: `C:\Users\daniel_trajano\Documents\progress-r-evidence\release-0.5.2\` (`timeline.txt`, logs brutos, `assets\`, `smoke\`, `homologation\`, `release-manifest.json`).

## 2026-12-02 — stage/46-product-polish — Etapa 46 (Fase 4 do PRD, itens sem dependência externa; PR #111 para `dev`, sem merge)

- Branch `stage/46-product-polish` a partir de `dev` 79b3bdb. Commits, em ordem: `ab654b7` `build(packaging): embed version resource in portable exe`; `5fa59fa` `docs(guide): add user guide in pt-BR and en`; `71951cd` `ci: run tests on windows`; `2d87754` `test: skip corpus-dependent tests without referencias`; `a2c4e1d` `test(gui): widen timer margin in slow DLC lookup test`; `00750de` `docs(progress): record stage 46`; `a3e779e` `docs(guide): correct WRKDIR description`; `46378cb` `docs(progress): correct sandbox evidence wording`; `93efae4` `test(packaging): fail closed when installer AppVersion differs from pyproject`; e o commit de alinhamento de evidências (`docs(progress): align stage 46 evidence`). Push de `stage/46-product-polish` e PR #111 para `dev` abertos (`gh pr create`); nenhum merge, nenhuma tag, nenhuma release.
- Versão do `.exe` portátil: `packaging/version_info.py` lê `[project].version` de `pyproject.toml` (única fonte) e gera o recurso de versão do PyInstaller (`build/version-info.txt`, fora do instalador). `build_release.ps1` deriva `-Version` do pyproject e recusa divergência. `verify_release.py --product-exe` exige FileVersion e ProductVersion iguais ao pyproject (leitura por `GetFileVersionInfoW`; sem build em teste). Lido no `progress-r-inspector.exe` gerado com `FileVersionInfo`: FileVersion `0.5.1`, ProductVersion `0.5.1`, ProductName e CompanyName `Progress R Inspector`, OriginalFilename `progress-r-inspector.exe`. O instalador continua só com o `.exe` (allowlist `verify_release.py` inalterada, exceto a checagem de que o spec embute o recurso).
- Guia de uso: `docs/guia-de-uso.md` (pt-BR) e `docs/user-guide.md` (en), linkados dos READMEs. Afirmações conferidas no código (`config.py`, `gui/main_window.py`, `inspection_service.py`, `encoding.py`, `cli.py`, `selftest.py`, `reconstruction.py`, `report.py`, `installer.iss`) e com saída real do CLI (`--help`; inspeção de `matador.r` gerando `matador.relatorio.json` e `matador.p`) e do autoteste do exe. Limites explícitos: reconstrutor parcial, sem banco, telas não reconstruídas, validação limitada, sem assinatura, Windows 11 apenas.
- CI: `.github/workflows/ci.yml`, `windows-latest`, Python 3.13, push e pull_request em `dev` e `main`, sem segredos: `pip install ".[desktop]"`, `compileall -q src tests packaging`, `unittest discover -s tests -v` com `PYTHONPATH=src`, `QT_QPA_PLATFORM=offscreen`, `PYTHONUTF8=1`, e `git diff --check origin/<base>...HEAD` em PR. Build, PyInstaller e Inno Setup fora do CI (próximo passo, com decisão de artefatos).
- Testes que dependem de `referencias/` (git-ignored, ausente em clone): 21 pulam com motivo quando `matador.r` ou `matador.w` falta (`tests/reference_corpus.requires_reference`): `test_compiler_profile` (2), `test_corpus` (3), `test_procedure_link_audit` (6), `test_procedure_records` (2), `test_r_code` (1), `test_reconstruction` (1), `test_report` (2), `test_segments` (4). Com corpus presente nenhuma asserção mudou. `tests/test_reference_corpus.py` cobre o guard.
- Verificações: suíte padrão `Ran 711 tests in 127.737s`, `OK (skipped=23)`; opt-in (`PROGRESS_R_EVIDENCE_GATE=1`, `PROGRESS_R_OPENEDGE_DLC=C:\Progress\DLC122`) `Ran 711 tests in 350.209s`, `OK (skipped=1)` (ambas depois do commit `93efae4`, que acrescentou 4 testes de fallback do `AppVersion`); clone limpo (medido antes desse acréscimo, 707 testes) sem `referencias/` (cópia dos arquivos rastreados e não ignorados) `Ran 707 tests in 88.887s`, `OK (skipped=45)`, antes desta etapa 21 erros/falhas nesse clone; `compileall` exit 0; `build_release.ps1` exit 0 (PyInstaller 6.13.0, Inno Setup 6.5.4), `Product version verified ... = 0.5.1`; `--self-test` do exe `status: pass`, exit 0; Sandbox `Invoke-Homologation.ps1` `status: pass` (install, self_test, gui_launch, uninstall, app_directory_removed; config preservada `True`), `wsb list --raw` igual antes e depois (`WindowsSandboxEnvironments: []`, sem ambiente residual); `git diff --check origin/dev...HEAD` sem saída. Hashes e horários em `C:\Users\daniel_trajano\Documents\progress-r-evidence\stage46-product\manifest.tsv`.
- Binários gerados (não publicados): `progress-r-inspector.exe` 45995098 bytes, SHA-256 `0B33FB2A4A09A8E2159CB6CCEC37E12AEFB17CCE7C574EC65337C1E622E1E351`; `progress-r-inspector-setup.exe` 47887779 bytes, SHA-256 `729BB5723EB0AE5E729D1B9A7ED43F87170FFB6311C15D97B1B271BC70146CC6`. Gerados em `dist/` e `installer-output/` (git-ignored), sobrescrevendo a saída anterior da 0.5.1 local.
- CI do PR #111: primeira rodada no commit `2d87754` (run `46869580593`) falhou com 1 teste (`test_gui_smoke.test_slow_dlc_lookup_does_not_block_ui_timer`: timer de 320 ms ainda não disparado após `qWait(330)` no runner Windows; código de produção não alterado). Correção no commit `a2c4e1d` (`test(gui)`): espera de 420 ms, asserções iguais; 5/5 execuções locais OK (verificação local do builder, não reproduz a falha do runner). Rodada no `a2c4e1d` (run `46870061144`, job `143421559889`): sucesso; `Ran 707 tests in 29.914s`, `OK (skipped=51)`; Python 3.13.17, PySide6 6.12.1; passo de `git diff --check` em PR OK. Os 51 pulados = 23 locais + 1 `test_phase1_acceptance` (corpus, pré-existente) + 21 de corpus (novos) + 6 de evidência retida ausente no runner (`test_assign_decoder`, `test_function_decoder_v14`; pulam com motivo). A contagem anterior "23 + 21 + 6" estava errada em 1. Commit de fallback `93efae4` (`test(packaging)`, `AppVersion` do `installer.iss` checado contra o pyproject): CI run `46873120655` success, `Ran 711 tests in 39.598s`, `OK (skipped=51)`.
- Decoder v14, regra congelada (`3DA9AF58B96C32417640F4FE5AA7DEEC19ACED0F436C078E309ABD7371CDF695`) e `gate-product-v14` inalterados. `README.md`/`README.en.md`: badge de testes atualizado para 707; links do guia.
- Pendências com motivo: Windows 10 e assinatura digital dependem de ambiente e decisão do usuário; homologação com usuários depende do usuário; build no CI aguarda decisão de artefatos. Graphify: `graphify update .` executado (grafo de 2026-12-01 estava anterior ao último commit); consultas usadas só como pista, fatos conferidos no fonte.

## 2026-12-02 — stage/45-release-0.5.1 — release v0.5.1 e encerramento da expansão do decoder (Fase 1, sem commit, sem tag, sem release)

- Branch `stage/45-release-0.5.1` criada com `git switch -c` a partir de `stage/44-construct-package` (que estava em `dev` 4b56926; `origin/dev` conferido = 4b56926). Alterações de Etapas 43 e 44 carregadas. Branch local `stage/44-construct-package` apagada com `git branch -d` (sem commits próprios).
- Decisão (2026-12-02): **expansão do decoder encerrada por ora.** Medições 43 e 44 não acharam construção isolada que complete procedures em número relevante (teto das 24 procedures com tamanhos provados: 0; limite de parada: < 10). Foco passa à **Fase 4 do PRD** (produção: instalador, documentação, diagnóstico, regressão por versão; avanço condicionado a homologação por usuários e ambiente-alvo).
- Aprendido nas Etapas 43 e 44, para retomada (sem decisão de implementar): `FIND` sem WHERE = 224 bytes (provado); `FIND` com WHERE depende da expressão (240/288/296, sem regra); `SYSTEM-DIALOG GET-FILE` = `0x72`, tamanho 88 em 1 caso real, 64/80 em sintéticos (cláusulas mudam o tamanho); `FOR EACH` = `condition handler layout` (não `0x73`/`0x102f`); `0x212f` (atributo de handle) não medido porque o sintético não reproduziu o bloqueio; `0x75`, `0x202f`, `0x56`, `0x24`, `0x0`, `0x4008` não medidos. Retomada exige holdout novo e prova por compilação controlada; onde retomar: `PROGRESSO.md` §1 (Etapa 45).
- Release v0.5.1 = `dev` atual: decoder v14 inalterado (regra congelada SHA-256 `3DA9AF58B96C32417640F4FE5AA7DEEC19ACED0F436C078E309ABD7371CDF695`); Etapa 42 (avisos de não validado removidos da saída visível, classificação mantida no JSON); Etapas 43 e 44 registradas. Métricas iguais à 0.5.0.
- Versão 0.5.1 em `pyproject.toml`, `packaging/installer.iss`, `packaging/build_release.ps1`, `src/progress_decompiler/gui/main_window.py`, README.md e README.en.md (badge, comando de build, seção "Release 0.5.1"). Entradas históricas inalteradas.
- Verificações (Fase 1): suíte padrão `Ran 695 tests in 129.903s`, `OK (skipped=23)`; opt-in (`PROGRESS_R_EVIDENCE_GATE=1`, `PROGRESS_R_OPENEDGE_DLC=C:\Progress\DLC122`) `Ran 695 tests in 334.974s`, `OK (skipped=1)`; `compileall` exit 0. O teste a mais (694 → 695) é o da Etapa 42 (`test_code_tab_shows_reconstructed_p_without_validation_notice`). Build `packaging\build_release.ps1` (Inno Setup 6.5.4) exit 0; `--self-test` pass; ProductVersion do instalador `0.5.1`. Homologação Windows Sandbox do instalador 0.5.1: `status: pass`; `wsb list --raw` vazio antes e depois; relatório validado por `packaging/homologation_report.py` com o SHA-256 do instalador.
- Assets: `progress-r-inspector-setup.exe` 47887397 bytes e `progress-r-inspector.exe` 45994165 bytes (SHA-256 em `SHA256SUMS.txt`). Nenhum commit, tag ou release criado nesta etapa.
- Evidência, manifesto e notas em `C:\Users\daniel_trajano\Documents\progress-r-evidence\release-0.5.1\` (`release-manifest.json`, `steps.jsonl`, `SHA256SUMS.txt`, `RELEASE_NOTES.md`, logs brutos, `smoke\`, `homologation\`).

## 2026-12-01 — stage/44-construct-package — Etapa 43 (medição negativa) e Etapa 44 Fase A (parada A)

Etapa 43 (`stage/43-find-foreach`, renomeada para `stage/44-construct-package`; sem commit; sem mudança de produto; decoder v14 e `gate-product-v14` inalterados). Medição de FIND/FOR EACH sem banco: primeiro bloqueio `stmt 0x141` 254 sem tela / 133 tela; sonda pulando só os alvos (`0x73`, `0x102f`, `0x41`, `0x141`) = 0 procedures completas. Sonda pulando qualquer statement desconhecido (teto, tamanhos por varredura, validação do sucessor 70% sem tela) = 24 completas, nenhuma por `0x141`. Compilação controlada OpenEdge 12.2 com TEMP-TABLE (sem `-db`; `step2\`): FIND FIRST/WHERE com NO-ERROR → `0x141`; FIND sem NO-ERROR → `0x41`; FIND NEXT NO-ERROR → `0x137`; FIND ... EXCLUSIVE-LOCK NO-ERROR → `0x142`; CREATE → `0x39`; MESSAGE → `0x1009`; FOR EACH (com/sem WHERE, BY) → `condition handler layout` (bloco iterativo; não `0x73`); CAN-FIND → `area count`. Rótulos anteriores `0x73`/`0x102f` = FOR EACH **não confirmados**. Layout de FIND/FOR EACH não derivado byte a byte. Evidência: `C:\Users\daniel_trajano\Documents\progress-r-evidence\stage43-find-foreach\RELATORIO.md`.

Etapa 44, Fase A (primeira parada): a regra de parada usada era circular (sonda aceitava só tamanhos já conhecidos). Corrigida pelo planner; não é mais base de decisão.

Etapa 44, Fase A' (`stage/44-construct-package`, sem commit): tamanhos de registro medidos por compilação controlada OpenEdge 12.2 sem `-db` (temp-table/variáveis; `sizes\src\s44a_all.p`, `s44b_rev.p`, `s44c_var.p`; sentinela `v = 1.`; localizador `+4` = linha, `+8` = 0; controle 2/2; posição independente em 21 construções). **Provados:** FIND sem WHERE = 224 (opcodes 0x41, 0x141, 0x37, 0x137, 0x142, 0x140 conforme NO-ERROR e kind; 9 variantes de lock/NO-ERROR); CREATE 24 (0x39); DELETE 32 (0x3a); MESSAGE 1 arg 88 (0x9/0x1009); OUTPUT TO 112 (0x6); OUTPUT CLOSE 32 (0x50); PUT 64 (0x51). **Não provados:** FIND com WHERE (240/288/296, depende da expressão); SYSTEM-DIALOG (sintético 64/80; real 88 em 1 caso validado, `dveni01a.r` pi-procura-arq, sucessor = IF linha 938); 0x75, 0x202f, 0x212f, 0x56 não medidos (o sintético de handle não reproduziu o bloqueio). Sonda das 24 procedures do teto com tamanhos provados: **0** completáveis → curva < 10 → **parada A' (regra nova)**; Fase B não executada. Limites e tabela: `C:\Users\daniel_trajano\Documents\progress-r-evidence\stage44-construct-package\RELATORIO-fase-A-prime.md`. Graphify: `update .` exit 0; query/explain/path registrados nos logs `stage44-construct-package-graphify*.log`.

## 2026-12-01 — stage/42-clean-output — remoção do aviso de não validado da saída visível (Fase 1, sem commit)

- Branch `stage/42-clean-output` a partir de `dev` 0660916 (`git pull --ff-only` já atualizado).
- Decisão do usuário (2026-12-01): seguir sem banco de dados; aviso de não validado removido da saída visível; classificação mantida no relatório JSON por exigência do PRD (RF-07/RF-08).
- Mudança: comentário `/* BEHAVIOUR: ... */` removido do `.p` (`reconstruction.py`, `_type_provenance_comments`). `BEHAVIOUR_EVIDENCE_NOTE` e `behaviour_evidence: none-for-rule` mantidos no JSON. Testes: `ReconstructionProvenanceTests` e `HandleReconstructionEvidenceTests` (`tests/test_function_decoder_v11.py`) passam a exigir ausência de `BEHAVIOUR` no `.p` e presença de `behaviour_evidence` no JSON; novo teste GUI offscreen (`tests/test_gui_smoke.py::test_code_tab_shows_reconstructed_p_without_validation_notice`).
- README.md e README.en.md: bloco "Não lançado (dev)". Entradas históricas de release (0.2.0, 0.3.0, 0.4.0) mantidas, pois descrevem o `.p` daquelas versões.
- Cabeçalho do `.p` (`reconstruction.py:273`): "unvalidated" removido por decisão do planner, agora "partial ABL; other content is documentary.". Mantidos `Result: PARTIAL NON-COMPILABLE` e o aviso documental (`:265-267`, RF-08). Testes: `ReconstructionProvenanceTests` exige ausência de "unvalidated" e presença de `Result: PARTIAL NON-COMPILABLE`.
- `graphify update .` executado (grafo git-ignored): 2221 nós, 5614 arestas, 81 comunidades; `GRAPH_REPORT.md` atualizado. Log: `progress-r-evidence\stage42-clean-output\graphify-update.log`.

## 2026-11-27 — stage/40-release-0.5.0 — preparação da release v0.5.0 (sem commit, sem tag, sem release)

- Branch `stage/40-release-0.5.0` criada com `git switch -c` a partir de `stage/38-observable-behaviour` (que estava em `dev` b8bb0e3; `origin/dev` conferido = b8bb0e3). Alterações de Etapas 38 e 39 carregadas. Branch local `stage/38-observable-behaviour` apagada (sem commits próprios).
- Versão 0.5.0 em `pyproject.toml`, `packaging/installer.iss`, `packaging/build_release.ps1`, `src/progress_decompiler/gui/main_window.py`, README.md e README.en.md (badge, comando de build, seção "Release 0.5.0", contagens de teste). Entradas históricas inalteradas.
- Suíte padrão `Ran 694 tests in 256.506s`, `OK (skipped=23)`; opt-in (`PROGRESS_R_EVIDENCE_GATE=1`, `PROGRESS_R_OPENEDGE_DLC=C:\Progress\DLC122`) `Ran 694 tests in 513.749s`, `OK (skipped=1)`; `compileall` exit 0.
- Build `packaging\build_release.ps1` (Inno Setup 6.5.4): `progress-r-inspector.exe` 45994185 bytes; `progress-r-inspector-setup.exe` 47887388 bytes, ProductVersion `0.5.0`. `--self-test` pass.
- Smoke de CLI (fonte do repo): `dvac01a.r` (APPLY decodificado) e `dvcp04a.r` (pi-trata-state decodificado, sem oráculo): exit 0; `.p` CP850 estrito com round-trip idêntico.
- Homologação Windows Sandbox do instalador 0.5.0: `status: pass`; `wsb list --raw` vazio antes e depois; relatório validado por `homologation_report.py` (exit 0).
- Evidências, manifesto e notas em `C:\Users\daniel_trajano\Documents\progress-r-evidence\release-0.5.0\` (`release-manifest.json`, `SHA256SUMS.txt`, `RELEASE_NOTES.md`, `smoke\`, `homologation\`).

## 2026-11-27 — Etapa 39: medição de pareamento de oráculos (somente medição, sem branch própria)

- Sem mudança de produto, sem `.r` executado, sem compilação OpenEdge, sem SAME/DIFF novo. Medição feita sobre o gate v14 (390 `.r`) e a Etapa 38, registrada na branch `stage/40-release-0.5.0`.
- Universo: 3317 unidades (2844 + 452 procedures; 1 + 20 funções); decodificadas 472 (218 sem oráculo hoje: 77 MAIN exato na rede, 81 caminho com prefixo de unidade remapeável, 6 basename único, 17 basename ambíguo, 10 sem candidato, 6 cobertura falha, 5 MAIN inacessível, 1 `no-definition`, 8 diretiva inline, 7 nome ausente).
- Projeção (sem mudança de produto): decodificadas +168 na união (C1 +77, C2 +81, C3 +6, C6 +4, C7 0; todas sem banco). Observáveis: decodificadas ganho 2; recusadas união +21 (17 com banco, 4 sem).
- Conclusão: ganho de oráculo observável (projeção) = 2, SAME não medido; gargalo = decoder e banco, não pareamento. Nenhum decoder v15 nesta etapa.
- Observáveis decodificadas: 31 = 28 com oráculo + 3 sem (2 `calcula-linhas` que ganham com C1; 1 `FUNCTION limpa-texto` sem ganho em nenhuma correção). Correção do número "2 SAME observáveis" (revisão do supervisor).
- Holdout: as projeções por split (derivação e holdout) também leram o holdout (contagens e pareamento). Nada foi freezado; a próxima regra do decoder precisa de holdout novo.
- Correção à Etapa 38: o rótulo "cabeçalho não reconhecido" (78) não se confirmou; são 78 sem `PROCEDURE`/`FUNCTION` com o nome no fonte. Os 143 com arquivo sem extração = 57 nome ausente + 8 diretiva inline + 78 sem definição.
- Reconciliação: "Etapa 29: 283/107" = contagem de arquivos `.r` por split (283 derivação, 107 holdout), não de unidades.
- Integridade: 12404 arquivos lidos, 0 diferenças size/mtime. Evidência: `stage39-oracle-pairing\RELATORIO.md` (hashes em `sha256-stage39.txt`).

## 2026-11-27 — stage/38-observable-behaviour — Etapa 38: universo observável e teto de ganho (investigação, parou após passo 3)

- Branch `stage/38-observable-behaviour` a partir de `dev` b8bb0e3; branch local apagada após `git switch -c stage/40-release-0.5.0` (sem commits próprios; alterações carregadas). Sem mudança de produto, sem commit, sem freeze v15, sem compilação OpenEdge nova.
- Navegação: `graphify query` ("gate-product-v14 function_gate observable harness oracle"; "stage 37 batch probe block size record skip") para localizar `function_gate.run_function_gate` (`function_gate.py:754`), `function_decoder.decode_procedures` (`function_decoder.py:1367`) e o oráculo; depois leitura direta de `function_decoder.py:523` (`proc_signatures`, modos 1/2/3) e `function_gate.py:754-953`. Grafo: `GRAPH_REPORT.md` de 2026-11-27 12:19 (não atualizado nesta etapa).
- Definição de observável: procedure com parâmetro de modo 2 (`OUTPUT`) ou 3 (`INPUT-OUTPUT`) na assinatura `PROC`, ou função (retorno). Banco: `FIND`, `FOR EACH`, `CREATE`, `DELETE`, `RELEASE`, `CAN-FIND`, `GET FIRST/NEXT/LAST/PREV`, `DO TRANSACTION`, `BUFFER-COPY` no texto do oráculo (regex; não por decode). Tela: marcador `C-Win` (heurística da Etapa 37).
- Universo (gate v14, 390 `.r`): 2845 unidades recusadas; observáveis por assinatura 475 (derivação 349, holdout 126); tela 23 (deriv.) / 0 (holdout) procedures, sem tela 320+1 / 126, ambíguo 5 / 0.
- Com oráculo de unidade: 104 (derivação 83, holdout 21). Com banco no oráculo: 91. Sem banco: 13 (derivação 12, holdout 1; tela 6, sem tela 7).
- Ranking por primeiro bloqueio (teto: o decoder para no primeiro bloqueio). Sem banco: `0x72` 3, `0 code base candidates` 3 (inclui `MostrarPopup`, holdout), `0x3c/1` 2, demais 1. Com banco (excluídas): `0 code base candidates` 35, `condition handler layout` 24, `0x141` 15, `UNDO initial` 8.
- Decisão: nenhuma construção sem banco atinge 10 (teto 3). Parou no passo 3; sem v15.
- Limites: contagens de holdout foram lidas nesta etapa antes de qualquer freeze; isso só importaria para uma futura v15, que deve usar holdout novo. Não medido: mensagens/`RETURN-VALUE` em corpos recusados; cadeia após o primeiro bloqueio (probe da Etapa 37 não refeito porque o teto já decide). "Etapa 29: 283/107" não reconciliado nesta etapa (reconciliado na Etapa 39: são arquivos `.r`). Sonda da Etapa 37 continua usando varredura heurística de tamanho (não validada por layout), sem uso nesta decisão.
- Verificações (sem mudança de código): suíte padrão `Ran 694 tests in 177.639s`, `OK (skipped=23)`; opt-in (`PROGRESS_R_EVIDENCE_GATE=1`, `PROGRESS_R_OPENEDGE_DLC=C:\Progress\DLC122`) `Ran 694 tests in 374.884s`, `OK (skipped=1)`; `compileall` exit 0; `git diff --check` exit 0.
- Scripts e saídas: `C:\Users\daniel_trajano\Documents\progress-r-evidence\stage38-observable\` (manifesto `manifesto-comandos.txt`, logs `analise-*.log`, scripts `s38*.py`).

## 2026-11-27 — stage/37-batch-programs — rodada 0x1016-b: vínculo registro→evento achado; decoder v14 (APPLY)

- Correção: a entrada da rodada 0x1016 abaixo afirmava que o evento não estava no registro. Errado: o registro tem `+12` = offset de pool do nó do evento; a análise anterior só comparou o registro (identico para CLOSE/CHOOSE) e olhou TXS. O nó, não o registro, é que muda (`pool+28` = comprimento do literal).
- Grafo: `graphify update .` (sem mudança desde a rodada anterior). Queries: `query "string literal pool TXS constant node"`, `explain "_expr_node"`, `query "statement record APPLY RUN MESSAGE 0x1016 procedure area"`. Achados confirmados no fonte: `_expr_node` `function_decoder.py:287`; literal `0x98` (TXS + u32(+16), comprimento u32(+20)) `:349-359`; `0x22` `:360`; `_run_name` `:592` (payload `0x25`, comprimento `+16`).
- E1 (só o evento muda; `s39_e1_*`): registro em `stmt+632` (CLOSE em `1475`, `X-EVT` em `1467`, por tamanho de TXS). `+12 = 8` (nó `pool+8`, `0x98`). Nó: `+16 = 4` (TXS+4), `+20` = comprimento (CLOSE 5, CHOOSE 6, VALUE-CHANGED 13, X-EVT 5). Diff de arquivo inteiro: `pool+28` (comprimento), texto em TXS+4..; também mudam hdr+80, hdr+727..759 (hash), stmt+116/284/524, TXS de linha. **Ruído**: `e1_close` vs `e4_line0` (mesmo código) diferem em hdr+80, hdr+181..201, hdr+727..759, stmt+116 e nomes temporários em TXS: a compilação não é determinística byte a byte; diff bruto não isola o evento.
- E2 (dois/três APPLY; `s39_e2_*`): cada registro tem `+12` próprio (8, 32, 56). `+28`: 288 e 320 nos não-finais, 0 no último (`cl_ch`: 288/0; `vc_ch_cl`: 288/320/0). `+28` não é o próximo statement (há RETURN depois com `+28 = 0` na APPLY única). Ordem de eventos = ordem de statement (`ch_cl` → CHOOSE, CLOSE). Sem tabela paralela por linha; `+28` não decodificado (recusado).
- E3 (duas procedures; `s39_e3_*`): cada procedure resolve o próprio evento (pi-a CLOSE/pi-b CHOOSE e inversa). Pool é do arquivo; sem tabela por procedure além do ponteiro do registro.
- E4 (`+12` vs linha; `s39_e4_line0`/`line30`): com 30 linhas a mais, `+12` continua 8; mudam tabela de linhas em TXS+109..117 (02,03,04 → 20,21,22 = +30) e `+4`. `+12` não é linha. Nos reais, `+12` é offset de pool (`0x3c08`…); nó lido em `pool+0x3c08` = `0x98` em 102/104.
- Vínculo aceito (critério 100% sintético + 100% derivação com oráculo): sintéticos 42 compilações, previsão exata em todos os decodificados; recusas nomeadas nos demais. Derivação 104/104 `local-exit` decodificados: 102 `"CLOSE"` (`0x98`), 2 `"CLOSE":U` (`0x25`, `+18 == 0x04`, payload em `+24`, sem fonte única para checar). Oráculo: 101 candidatos concordam com `APPLY "CLOSE"`.
- Hipóteses descartadas: (a) evento como índice ordinal de TXS (TXS é tabela compartilhada; nomes reais `empresa`, `c-prog-gerado`); (b) `+28` como ponteiro do evento (é 0 na APPLY única com evento); (c) evento em pool como string inline (só `0x25` com `:U`); (d) evento por número de linha (`+12` não muda com linhas).
- Decoder v14 (`src/progress_decompiler/function_decoder.py`, `_apply`, render `APPLY {evento} TO {alvo}.`): alvos THIS-PROCEDURE (`+26 == 0x7D`, `+20 == 5`) e handle-variável (`0x7F`, `+20` = nó `0x22` tipo 10). Recusas nomeadas: `APPLY record fields not verified` (`+16`/`+28`), `APPLY event is not a CHARACTER string or variable`, `APPLY inline constant not verified`, `APPLY target kind not verified` (FRAME estático, flag `0x02`), `APPLY handle target is not a handle reference`. Testes: `tests/test_function_decoder_v14.py` (30 casos sintéticos exatos + 6 recusas nomeadas).
- Freeze: `expr-37\decode-rule-v14.py`, SHA-256 `3DA9AF58B96C32417640F4FE5AA7DEEC19ACED0F436C078E309ABD7371CDF695` (final, 12:49). Primeiro freeze (12:42:13, `90C14AF4…`) tinha a constante `RULE_SHA256` obsoleta (v13); a lógica do decoder é idêntica nas duas cópias (a única linha diferente é a constante). Convenção herdada do v13: arquivo congelado com `FROZEN-SELF-REFERENCE`; módulo do produto carrega o SHA do arquivo. Ordem real: (1) sintéticos e derivação, sem holdout; (2) freeze 1, 12:42:13 (`90C14AF4…`); (3) gate r0 com holdout exposto sob o freeze 1, 12:42:20 local (15:42:20 UTC); (4) freeze final, 12:49:04 (`3DA9AF58…`), trocando só a constante `RULE_SHA256`. Logo, o holdout foi lido sob o freeze 1. A lógica é idêntica nos dois freezes: a diferença entre o congelado e o produto é só a constante.
- Gate `gate-product-v14` (corrigido, 15:49–15:56 UTC; `rule_sha256` 3DA9…): 3317 unidades; 2420 SAME, 0 DIFF, 0 SAME-ERROR; compilações 164 (158 na v13). Procedures decodificadas: derivação 222 → 327; holdout 84 → 125; funções 20 → 20 (19 + 1 holdout). Novas 146 = `local-exit` (derivação 105: 56 SAME vacuoso + 49 sem oráculo; holdout 41: 22 + 19); 145 em classe tela e 1 ambíguo (`esp_pedidos_wms.r`). Perdidas 0. Motivos recusados alterados 0. Estados de `same` 174 → 252; `no-oracle` 150 → 218; `dependency-not-decoded` 2 → 2.
- SAME vacuoso: `local-exit` sem parâmetros/retorno; `calls` = 1 por unidade com `value_rec = value_ora = RV=V0:` e 0 mensagens nos dois lados (78 casos). APPLY não é observável pelo harness; contam como "compilação/sintaxe", não comportamento.
- Gate `gate-product-v14-r0-stale-pin` (gate r0, 15:42:20–15:47:59 UTC = 12:42:20–12:47:59 local, com holdout, sob o freeze 1; `rule_sha256` obsoleto 0F5C…): mantido como registro. Mesmos números do gate final.
- Testes (Fase 2, 2026-11-27): suíte padrão final `Ran 694 tests in 157.661s`, `OK (skipped=23)` (13:18:09 → 13:20:48 local; inclui 2 testes de rastreabilidade v14); opt-in (`PROGRESS_R_EVIDENCE_GATE=1`, `PROGRESS_R_OPENEDGE_DLC=C:\Progress\DLC122`) `Ran 694 tests in 374.297s`, `OK (skipped=1)` (13:20:52 → 13:27:07). Teste focado `test_function_decoder_v14.py` com `PROGRESS_R_EVIDENCE_GATE=1`: `Ran 5 tests`, `OK`. (Números da rodada, antes da Fase 2: 692 / 218.848 s e 420.884 s.) `test_function_decoder.py`: oráculo v14 (`expr-37`) e 452 procedures; `test_function_decoder_v13.py`: `test_rule_identity_is_v14`. `compileall` exit 0; `git diff --check` exit 0 com aviso de EOL (`LF will be replaced by CRLF`): o arquivo está LF como no índice; trocar o EOL mudaria bytes do freeze.
- Limites: sem validação comportamental de APPLY; multi-APPLY, evento variável global, `:U` geral, FRAME estático recusados; compilações sintéticas de um procedure isolado; `+28` não decodificado.

## 2026-11-27 — stage/37-batch-programs — rodada 0x1016 (`local-exit`): evento do APPLY não recuperável do registro (sem implementação)

- Grafo: `graphify update .` (grafo estava em 99ab2adc; HEAD 8dec779; `.gitignore` exclui `/referencias`, nenhum nó de referencias). Queries: `query "where does the decoder handle statement records..."`, `query "procedure local-exit APPLY THIS-PROCEDURE condition handler layout"`, `query "RCode condition handler and area parsing for procedures"`. Pontos achados no grafo e confirmados no fonte: `_stmt` `function_decoder.py:987`, `_seq_loop` `:931`, `_run` `:606`, `_attr_ref` `:409`, `_expr_node` `:287`, `_system_handle` (só no rascunho v14, `stage34-opcode-9d\draft-v14-not-frozen\`).
- Confirmação do 145: 145 procedures (104 derivação / 41 holdout; 145 arquivos; todas `local-exit`) completam na sonda ao pular só `0x1016`; no gate v13 o primeiro bloqueio dessas 145 é `0x1016` (`gate-1016-count.json`; 146 com primeiro bloqueio `0x1016` no gate inteiro). Validação do sucessor: a sonda NÃO validou `0x1016` (varredura de 8 bytes; o registro real tem 32). O resultado da sonda para `0x1016` estava errado por método; o registro foi medido diretamente.
- Rótulo (oráculo, só derivação): `APPLY "CLOSE" TO THIS-PROCEDURE. RETURN.`. 12 fontes únicas: 12/12. Fontes candidatas: 101 de 104 com corpo idêntico em todos os candidatos; 3 sem fonte extraída.
- Layout (13 compilações OpenEdge 12.2 em temp, `synth-1016\`): registro de 32 bytes; `+0` `0x1016`; `+4` linha; `+8` 0; `+16` 0; `+20` = 5 e `+26` = `0x7D` (THIS-PROCEDURE); variável-handle = `+20` ponteiro de pool e `+26` = `0x7F`; FRAME estático = `+20` = 1 e `+26` = 2; `+28` = 0 com um único APPLY (com dois APPLY, `+28` = `0x120`); próximo statement em `+32`. `+12` varia (8 em sintéticos; `0x3c08` nos reais), não verificado.
- Evento: `CLOSE`, `CHOOSE` e `VALUE-CHANGED` produzem registros de 32 bytes idênticos (`s38a_canon`, `s38c_choose`, `s38l_value_changed`). A única diferença é o texto no bloco TXS (ex.: `s38a_canon` offset 1595). Nenhum ponteiro comprovado para ele (busca de u32 com bases de arquivo, pool, stmt_base, TXS). Nos 145 reais, `CLOSE` aparece em todos; `VALUE-CHANGED` em 135: presença não identifica o evento.
- Decisão: sem decoder v14, sem freeze, sem gate v14, sem holdout de `0x1016`. Ganho 0 procedures. Motivo: `APPLY` sem evento verificado não é reconstrução (regra: texto inferido não é comportamento verificado).
- Verificações finais (`rodada-1016\verify-record.json`, timestamps Python): suíte padrão `Ran 689 tests in 146.211s`, `OK (skipped=23)`; opt-in (`PROGRESS_R_EVIDENCE_GATE=1`, `PROGRESS_R_OPENEDGE_DLC=C:\Progress\DLC122`) `Ran 689 tests in 368.436s`, `OK (skipped=1)`; `compileall` exit 0; `git diff --check` exit 0.
- Limites: nenhuma procedure nova; sonda descartável não é prova; 13 compilações sintéticas de um procedure isolado (não cobrem TXS compartilhado de programa real).

## 2026-11-27 — stage/37-batch-programs — Etapa 37: programas sem tela (investigação, parou após passo 3)

- Branch `stage/37-batch-programs` a partir de `dev` 8dec779; sem commit; sem mudança de produto, regra congelada v13 e gate `gate-product-v13` inalterados. Suíte padrão `Ran 689 tests in 191.539s`, `OK (skipped=23)`; opt-in `PROGRESS_R_EVIDENCE_GATE=1` + `PROGRESS_R_OPENEDGE_DLC=C:\Progress\DLC122` `Ran 689 tests in 403.329s`, `OK (skipped=1)`; `compileall` exit 0; `git diff --check` exit 0.
- Critério de classe (textual, no `.r`): **tela** = contém `C-Win`; **ambíguo** = sem `C-Win` mas com `adm-` ou `CHOOSE`; **sem tela** = demais. Gate v13 (390 `.r`): tela 159 (derivação 114, holdout 45), sem tela 229 (167 / 62), ambíguo 2 (derivação). Corpus recursivo tem 445 `.r`; 55 fora do gate v13 (não medidos). Marcadores (445): `C-Win` 159; `adm-` 161; `FRAME` 50; `DEFINE FRAME` 0; `VIEW-AS` 0.
- Procedures (gate v13): sem tela 1142 (decodificadas 12); tela 2087 (290); ambíguo 67 (4). Funções sem tela 21 (20 decodificadas). Sem tela, primeiro bloqueio das 1130 recusadas: `0x141` 253; `0 code base candidates` 189; `condition handler layout` 162; `0x75` 80; `area count` 34; `ASSIGN target outside function frame` 34; `UNDO initial item overrun` 34; `UNDO initial list terminator` 33; `0x6f` 31; `expr 0x43/0` 28; `reference outside function frame` 28; `0x73` 21; `0x202f` 21; `0x4008` 19.
- Sonda descartável (script fora do produto, `scripts\s37f.py`): `Probe` subclasse de `RCode` que pula registro de statement não suportado, com tamanho por varredura de cabeçalho. Validação do sucessor (offsets decodificados vs varredura): sem tela 86/113, tela 184/189, ambíguo 8/8. Primeiro bloqueio da sonda coincide com o gate em 1033/1033 casos. Procedures decodificadas sem pular: 306 e funções 20 (iguais ao gate).
- Ganho de procedures completáveis (sonda, derivação/holdout): sem tela 6 / 0 mesmo liberando todos os statements desconhecidos; tela 117 / 41 (fora do escopo). Por construção isolada, sem tela: 0 completas para todos os `0x..`.
- Encadeamento sem tela: após `0x141` (253), próximo bloqueio `expr 0x2a/1` em 225 casos; após `0x75`, `expr 0x2a/1` 39 e `block end overrun` 35. Suspeita: `0x2a/1` é operando do próprio registro `0x141` (não verificado; a varredura pode ter pulado registro mal dimensionado).
- Rótulo por oráculo (derivação, só para rotular): 40 `.r` com fonte única verificada (`oracle-index-stage31.json`); 232 ambíguos não usados. Sem tela, 90 procedures refusadas rotuladas: `0x75` 24 (NEXT/ASSIGN 24/24, rótulo fraco), `0x73` 6 (FOR EACH 6/6), `0x4008` 5 (UNDO/IF/PUT 5/5), `0x41` 4 (FIND/DELETE/MESSAGE 4/4), `0x102f` 3 (FOR EACH/NO-LOCK 3/3; EXPORT 2/3). `0x141` sem rótulo (0 procedures com fonte única).
- Decisão: regra do passo 4 (projeção < 10 procedures completas para todas as construções candidatas). **Parou após passo 3**: sem decoder v14, sem freeze, sem compilação OpenEdge controlada, sem gate `gate-product-v14`/holdout-37. Holdout usado só para contagem de distribuição do passo 2.
- Evidências: `C:\Users\daniel_trajano\Documents\progress-r-evidence\stage37-batch-programs\` (`scripts\`, `analysis\`, `suite-std.*`, `suite-optin.*`, `compileall.*`, `diff-check.*`).
- Limites: classe tela/sem tela é heurística textual (`C-Win`), não validada contra o oráculo; sonda não reconstrói corpo, só mede encadeamento; validação do sucessor 76% em sem tela; rótulos com n pequeno.

## 2026-11-27 — stage/36-release-0.4.0 — preparação (sem commit, sem tag, sem release)

- Branch `stage/36-release-0.4.0` a partir de `dev` 7834d3f. Versão 0.4.0 em `pyproject.toml`, `packaging/installer.iss` (AppVersion), `packaging/build_release.ps1` (default), `src/progress_decompiler/gui/main_window.py` (texto Sobre), README.md e README.en.md (badges, seção "Release 0.4.0", comando de build, contagens de teste). Entradas históricas inalteradas.
- Suíte padrão `Ran 689 tests in 134.245s`, `OK (skipped=23)`; opt-in `PROGRESS_R_EVIDENCE_GATE=1` `Ran 689 tests in 353.531s`, `OK (skipped=1)` (skip: teste de sintaxe PowerShell, opt-in com `PROGRESS_R_TEST_POWERSHELL=1`); `compileall` exit 0.
- Build `packaging\build_release.ps1` (Inno Setup 6.5.4): `progress-r-inspector.exe` e `progress-r-inspector-setup.exe` gerados; ProductVersion do setup `0.4.0`; `.exe` portátil sem recurso de versão (como na v0.3.0).
- Smoke: `--self-test` com `status: pass`; CLI sobre `dvac01a.r` (pi-trata-state/state-changed; `.p` decodifica como CP850 estrito, não é UTF-8, só CRLF) e sobre `s34synth-s.r` (SESSION:, sintético). Corpus sem procedure decodificada usando atributo (0 no gate v13).
- Homologação Windows Sandbox do instalador 0.4.0: `status: pass` (install, executable_present, self_test, gui_launch, uninstall, app_directory_removed). `wsb list --raw` vazio antes e depois.
- Etapa 35 registrada abaixo (investigação, sem mudança de produto).
- Evidências, manifesto e notas em `C:\Users\daniel_trajano\Documents\progress-r-evidence\release-0.4.0\` (`release-manifest.json`, `SHA256SUMS.txt`, `RELEASE_NOTES.md`, `smoke\`, `homologation\`).

## 2026-11-27 — stage/35-main-block-scope — Etapa 35: escopo do bloco principal (investigação, sem mudança de produto)

- Branch `stage/35-main-block-scope` a partir de `dev` 7834d3f; sem commit. A branch local foi apagada depois (vazia, sem commits próprios). Evidência em `stage35-main-block/RELATORIO-stage35.md` (fora do repo).
- Medição no gate v13 (primeiro bloqueio, corpus inteiro): procedures com bloqueio de escopo global: derivação 190 de 2416, holdout 64 de 877. Por motivo, derivação / holdout: `reference outside function frame` 49 / 7; `ASSIGN target outside function frame` 32 / 15; `attribute object kind not verified` (frame/objeto estático) 109 / 42.
- Compilação controlada OpenEdge 12.2 em temp isolado: `s35A` (15686 bytes; 7 variáveis de módulo, `DEFINE FRAME fx`/`fy`, 14 procedures) e `s35B` (5886 bytes; outros nomes, ordem diferente, sem UNDO, 4 procedures).
- Layout observado: cada procedure tem id de frame NO-UNDO próprio; frame de módulo = 0. Referência a global = nó `0x22`, aridade 1, tamanho 24; frame em +16 (0), slot em +18, dtype em +20. Tabela de variáveis de módulo com entradas de 0x18 bytes (`[0]=0x04`, dtype em `[1]`, flags em `[4..5]`, valor inicial em `[6..]`); em s35A a tabela tem 7 entradas em 1441 (slots 2..8), em s35B tem 3 em 969; em ambos `tabela − k = 442`. Nomes ficam no TXS em ordem de declaração, não na entrada da tabela. `FRAME fx:HANDLE` e `FRAME fy:HANDLE` geram nós 0x9D idênticos; a diferença entre os `.r` está em bytes fora do nó (959, 991, 1823; nó em 1415) com valores 04/07 coincidentes com deslocamentos TXS de `fx`/`fy`, sem vínculo comprovado.
- Hipótese H1 (`k+442` é a tabela; nome = primeiros N identificadores do TXS): **rejeitada no corpus real**. Em dvac01a, dvca01a e es0001, `k+442` é zero (entrada em `k+456`); a heurística de maior sequência de entradas valida só 32 de 281 arquivos. TXS real é tabela de símbolos compartilhada, sem correspondência nome↔slot. Referências "outside frame" usam frames 0, 1, 2, 23, 58; frame 1 aparece em 14 casos, então não é só frame de módulo. Sonda só na derivação; holdout não usado para desenhar hipótese.
- Projeção da sonda (sem validação de comportamento): **0 procedures ganhas** na derivação. Próximos bloqueios: 109 objeto estático, 49 referência fora do frame, 31 ASSIGN fora do frame.
- Verificado: frame 0 = módulo; slot → dtype na tabela de módulo; ordem de declaração = ordem TXS = ordem da tabela (sintético, 2 variantes). Não verificado: localização da tabela em arquivo real; mapa nome↔slot em arquivo real; identidade de frames estáticos (`fx` vs `fy`).
- Próximos passos de pesquisa (não feitos): (a) ponteiro da tabela de módulo com compilações que variem nº de globais, UNDO e include; (b) vínculo tabela→TXS; (c) estrutura de widget que liga 0x9D a `DEFINE FRAME`. Critérios de aceite de qualquer implementação futura: 100% das ocorrências da derivação com nome e tipo verificados; holdout só após freeze; `DEFINE VARIABLE` dos globais usados na saída `.p`.
- Decisão: parar a implementação de escopo global. Foco muda para programas sem tela. Produto, regra congelada v13 e gate inalterados.
- Limites: sem alteração de produto; rede não acessada; cerca de 1 dia de agente, parado no passo 4 conforme escopo.

## 2026-11-27 — stage/34-opcode-9d — Etapa 34, rodada 2: handles (v14 rascunho), sem freeze e sem ganho

- Graphify: `graph.json` defasado (report de 2026-11-11 contra commit de 2026-11-26); `graphify update .` rodado (AST, 2190 nós). `graphify.exe` em `%USERPROFILE%\.local\bin` (PATH sem entrada). Consultas usadas: `explain "_attr_ref"` (função_decoder.py:L409 confirmado no fonte).
- Compilação controlada (temp isolado, `stage34-opcode-9d/synth-v14/`): `VALID-HANDLE` sobre handle parâmetro/local/WIDGET-HANDLE, atributo handle (`ph:FRAME`), `THIS-PROCEDURE`, `SESSION:FIRST-CHILD`; `ph = ?`, `ph <> ?`, `ph:FIRST-CHILD = ?`; atribuição de handle, atributo handle e `THIS-PROCEDURE`/`SESSION` a variável handle. Layouts: `VALID-HANDLE` = 0xC4, aridade 1, LOGICAL, filho em +16 (handle ref 0x22, atributo 0x9D tipo 10 ou sistema 0x9F); sistema 0x9F/1 com byte de código no filho (5 = THIS-PROCEDURE, 20 = SESSION); comparação = 0x0F/0x10 com constante `?` (tipo 10, flag 0x02) em segundo filho; `SESSION:FIRST-CHILD` = id 0x408C (mesmo id de `FIRST-CHILD` em handle).
- Estático: `FRAME fx:HANDLE` = 0x9D objeto palavra 1, flag 0x02 (mesmo que `frame f-relat:handle` do corpus). Nós de `fx` e `fy` são idênticos. Diferença de compilação entre `fx` e `fy` (arquivos `frame-name/fv-fx.r`, `fv-fy.r`): nomes em TXS (deslocamentos 4 e 7) e alguns bytes com valores 04/07 fora do nó (posições 959, 991, 1823; raiz em 1415). Vínculo entre esses bytes e a referência não comprovado: nome não recuperável, recusa nomeada.
- Rascunho v14 implementado (não congelado; fora do produto em `draft-v14-not-frozen/`). Medição pré-freeze só na derivação (`s34b_pre.py`, sem abrir holdout): 222 → 222 decodificadas, 0 ganhas, 0 perdidas. Próximos bloqueios das 360 procedures do escopo: 122 `reference outside function frame` (referências a variáveis/widgets da main block), 109 `attribute object kind not verified` (frame estático), 102 `unsupported statement record` (statements fora de escopo), 23 ponteiro não-handle, 3 `ASSIGN target outside function frame`, 1 `unsupported statement record NxNf`.
- Decisão: passo 6 do escopo (parar sem evidência de ganho). Produto restaurado para regra v13 congelada (SHA-256 da linha `RULE_SHA256` = `0F5C...`, bytes idênticos ao que estava no manifesto da rodada 1). Sem freeze v14, sem gate v14, sem leitura de dados holdout nesta rodada. Desvio registrado: a v13 foi desenhada com contagens do holdout antes do freeze (rodada 1); esta rodada não fez isso.

## 2026-11-27 — stage/34-opcode-9d — Etapa 34: decoder v13 (referência de atributo 0x9D), sem ganho de procedures

- Investigação: 482 procedures tinham `opcode 0x9d` como primeiro bloqueio (derivação: 350 aridade 2 e 4 aridade 3; holdout: 128 aridade 2). Além disso, `0x7d/0` (2 no holdout) pertence ao motivo normalizado `opcode NxNd/N`, mas não é 0x9d.
- Construção identificada por compilação controlada OpenEdge 12.2 (`stage34-opcode-9d/synth/s34synth-h.r`, 25 procedures; `synth/s34synth-s.r`, 19 procedures; temp isolado): nó `0x9D` de 32 bytes = `OBJETO:ATRIBUTO`. Cabeçalho: tipo do resultado em +0, aridade 2 em +1, opcode em +2, tamanho 32 em +6, deslocamentos 16 e 24 em +8/+10. Sub-registro A (+16): id do atributo u16 em +18, byte de etiqueta +20 = `0x08`. Sub-registro B (+24): palavra de objeto u16 em +24, flag u16 em +30.
- Objeto: `SESSION` = palavra 20 com flag `0x7D`; variável-handle = palavra é deslocamento de pool para nó de referência (tipo 10, aridade 1, opcode `0x22`) com flag `0x7F`. Verificado em 100% das ocorrências `SESSION`/handle da derivação e do holdout com essas duas formas; demais formas (ponteiros fora dessas duas classes, por exemplo `frame x:handle` estático, flag `0x02`) ficam recusadas com motivo nomeado.
- Ids de atributo: compilações sintéticas dão id estável por atributo, inclusive com contextos diferentes (`SCREEN-VALUE` = `0x4202` em `ph:` e em `hl:`; `SESSION:DISPLAY-TYPE` = `0x47a4` em duas procedures). Tabela só com nomes compilados (`function_decoder.ATTR_TABLE`).
- Implementação: `function_decoder.py` (v13; `_attr_ref`; `ATTR_TABLE`); regra congelada `expr-34/decode-rule-v13.py` (SHA-256 `0F5C337BA4BE4A63001EC92B650A5DF7587C02F6A7B0EB236C73A8C206E68A29`) criada antes do gate de holdout; produto difere só na linha `RULE_SHA256`, como em v12. Testes: `tests/test_function_decoder_v13.py` (unitários e opt-in com sintético); ajustes em `test_function_decoder.py` (regra congelada v13 no corpus), `test_function_decoder_v11.py` (`ref_attr` agora decodifica `lv3 = p:NAME.`, compilação verificada) e `test_function_decoder_v12.py` (identidade removida; produto é v13).
- Resultado: **procedures decodificadas 306 → 306** (derivação 222 → 222; holdout 84 → 84). Nenhuma procedure nova; nenhuma perdida. Gate corpus `gate-product-v13` (3317 unidades, 390 `.r`): 2342 SAME, 0 DIFF; comportamento igual ao v12 (derivação: 109 `same`, 112 `no-oracle`, 2194 recusadas, 1 `dependency-not-decoded`; holdout: 46 `same`, 37 `no-oracle`, 793 recusadas, 1 `dependency-not-decoded`). Não há SAME novo, então nenhum SAME de lógica nova foi adicionado. Holdout-34: 128 unidades com motivo alterado (de `opcode 0x9d/2` para os motivos nomeados); critério: status ou texto de motivo diferente entre v12-x33 e v13.
- Por que sem ganho: nos 482 casos, o primeiro bloqueio depois de v13 passa a ser outro: `VALID-HANDLE` (`0xC4/1`, 115 derivação + 45 holdout); objeto estático `frame x:handle` (109 + 42); handle-valued `FIRST-CHILD`/`NEXT-SIBLING`/`FRAME` recusados pela regra v11 (102 + 41); ponteiro não-handle (23); aridade 3 (4); `reference outside function frame` (1).
- Limites: a tabela cobre só os nomes compilados; `WIDTH-CHARS` (tipo 4 no R-code) não entrou por falta de evidência do tipo declarado; sem gate comportamental de procedure nova (nenhuma decodificou); pool fora de classe verificada recusado, não interpretado; holdout não usado para desenhar a tabela; contagens e layout do holdout vistos antes do freeze (desvio registrado). Compartilhamento de rede inacessível nesta rodada; oráculos lidos de `referencias/` (sibling `.w`/`.p`).

## 2026-11-26 — stage/33-oracle-extractor — Etapa 33: extrator de oráculo com diretivas de pré-processador

- Diagnóstico (`function_gate.py`, versão anterior à Etapa 33): o cabeçalho `PROCEDURE` era reconhecido por `header.fullmatch(command)` sobre o texto desde o último terminador; `&ENDIF` ou `&ANALYZE-*` antes do cabeçalho deixavam o comando sem casar. Corpus (173 fontes `.p/.w`, linhas que começam com `&`): 82 arquivos com `&IF`/`&ENDIF`, 81 com `&SCOPED-DEFINE`, 80 com `&GLOBAL-DEFINE`, 8 com `&ANALYZE-SUSPEND` e 7 com `&ANALYZE-RESUME`. Entre as 293 procedures decodificadas `no-oracle` do gate v12: 144 (72 `pi-trata-state` + 72 chamadores) falhavam por esse motivo ou por dependência sem oráculo; 136 sem par `.p/.w`; 7 sem definição no fonte; 6 com diretiva inline.
- Regra: diretivas de linha (primeiro token `&`) são removidas da máscara de código antes de procurar cabeçalho e corpo. Fora do corpo, aceita qualquer diretiva e recusa cabeçalho sob `&IF` aberto ou com `&ENDIF` sem `&IF`. Dentro do corpo, aceita só `&ANALYZE-*`. Diretiva não-linha (`&IF` no meio de comando) recusa o arquivo.
- Motivos explícitos: `preprocessor-conditional-in-body`, `definition-inside-conditional`, `unbalanced-conditional`, `inline-preprocessor-directive`, `nested-routine-header`, `no-definition`, `ambiguous-definitions`, `ambiguous-terminator`, `unbalanced-end`, `unterminated-body`.
- Testes: `tests/test_oracle_preprocessor.py` (19 casos: aceitação e recusa de cada forma pedida, FUNCTION igual, `&ELSE` solto). Suíte padrão `Ran 674 tests`, `OK (skipped=20)`; opt-in `Ran 674 tests`, `OK (skipped=1)`.
- Após o gate: `&ELSE`/`&ELSEIF` sem `&IF` aberto passou a recusar (`unbalanced-conditional`). Reextração completa: 1722 idênticos, 72 novos, 0 alterados (`extract-compare-p2.txt`); o gate não foi refeito porque o texto extraído não mudou.
- Composição dos 2342 SAME: 1440 (144 unidades × 10) vêm de `pi-trata-state` (CASE vazio, no-op) e chamadores `state-changed`. Mensagens do OpenEdge não são comparadas.
- Driver do baseline `gate-product-v12` (902 SAME): não há driver no repo nem script de registro; o `gate-product-v12.raw.log` só tem 3 linhas-resumo. Limite declarado; o baseline foi usado pelo `gate-summary.json` e pela regra `E0B0C341…`, idêntica à do gate novo.
- Não-regressão: 1794 pares (arquivo, rotina) com SHA-256 do texto extraído antes/depois: 1722 idênticos, 72 novos (todos `pi-trata-state`), 0 perdidos, 0 alterados. Evidência: `extract-compare-final.txt`.
- Gate corpus `gate-product-v12-x33` (CLI do produto, decoder v12): 2342 SAME (era 902), 0 DIFF, 158 compiladas. Holdout (split da Etapa 29): 728 SAME (era 288), 0 DIFF. Unidades `no-oracle` → `same`: 144 (derivação 100, holdout 44).
- Runner s33 da Etapa 32 vs gate do produto: 47 de 72 `pi-trata-state` batem. As outras 25 têm fonte só em compartilhamento de rede (PROPATH), fora de `referencias/`; o produto as marca `unmatched`. O produto valida 26 `pi-trata-state` a mais que o runner.
- Risco aberto: 8 `.r` (16 unidades) validados contra `referencias/*.w` cujo SHA-256 difere da fonte de rede casada por índice `exato` (`oracle-sha-network-vs-referencias.txt`). Pareamento do produto não mudou.
- Pré-processador OpenEdge (`COMPILE ... PREPROCESS`) avaliado por leitura e não adotado; ver PROGRESSO §3.
- Decoder v12 e regra congelada `expr-32/decode-rule-v12.py` inalterados.
- Evidências: `C:\Users\daniel_trajano\Documents\progress-r-evidence\stage33-oracle-extractor\`.

## 2026-11-26 — stage/32-entry-case — Etapa 32: decoder v12 (ENTRY/3, CASE sem WHEN)

- Layout derivado de compilação controlada OpenEdge 12.2 (temp isolado; `stage32-entry-case/synth/s32synth.r`, 25 procedures; sonda de ENTRY/2 e /3, CASE com WHEN único/múltiplo, `OR WHEN`, OTHERWISE, DO em WHEN, CASE aninhado, CASE vazio/só OTHERWISE).
- Regra v12 congelada antes dos gates: `expr-32/decode-rule-v12.py`, SHA-256 `E0B0C3419300B566EEB4CDE3F138FABF58BD3CFB3ED70F83B874C16742DC23ED` (CRLF preservado).
- Procedures decodificadas: 166 → 306 (derivação 122 → 222; holdout 44 → 84). `pi-trata-state` 140/140. Recusas remanescentes: `opcode NxNd/N` (354 derivação), `CASE` com ponteiro de saída não derivado (sintético c15).
- Gates: corpus `gate-product-v12` 902 SAME, 0 DIFF, 158 compiled. Holdout-32: 40 unidades, 0 SAME, 0 DIFF.
- Validação com dependência decodificada (runner s33 fora do repo; sem injeção de texto igual nos dois lados): `pi-trata-state` `same-strict-oracle` 50 (derivação) + 22 (holdout), chamadores `validated-with-decoded-dependency` 50 + 22; 0 DIFF; SAME por chamada 1080 / 440. `pi-trata-state` decodificada em 140 `.r`: 72 com fonte mapeada (validadas); 68 sem fonte mapeada (não validadas, só compiladas). Correção: a versão anterior (`validated-with-oracle-dependency` com texto original injetado nos dois lados) era tautológica e foi descartada; runs s33 com diretório existente e run1 com bug de CRLF preservados como `s33-run1-crlf-bug-*` e `s33-run2-direxists*`.
- Novos SAME do gate corpus (882 → 902): todos em `dver02a.r` (`pi-trata-state` 10, `state-changed` 10), gate do produto sem injeção.
- Evidência comportamental de CASE: só CASE vazio (`pi-trata-state`); CASE com WHEN/OTHERWISE: só cobertura sintética de renderização.
- Limites: extrator de oráculo do produto não reconhece procedure precedida de `&ENDIF` sem terminador (follow-up Etapa 33); o runner s33 usa extrator estrito só para essa forma (único nome com sucesso: `pi-trata-state`); mensagens não comparadas; suíte opt-in verde na rodada anterior (655, `OK (skipped=1)`).
- Evidências: `C:\Users\daniel_trajano\Documents\progress-r-evidence\stage32-entry-case\`.

## 2026-11-26 — stage/31-propath-oracles — Etapa 31: validação com oráculos de fontes (somente evidência)

- Autorização do usuário (2026-11-26): ler a configuração de caminho de fontes da aplicação para achar fontes-oráculo. Somente leitura: nada criado, alterado, movido ou apagado nas unidades de rede; compilações e WRKDIR só em temp local; `.r` de rede nunca executado; nada de conteúdo de rede no repo, commits, PRs, README, release ou testes. Detalhes de caminhos e hosts ficam só no manifesto externo.
- Configuração de caminho de fontes: encontrada nos arquivos de configuração do cliente da aplicação (compartilhamento de rede, somente leitura; duas variantes, 32 e 64 bits, com 60 e 79 entradas; a maioria dos diretórios existe). A varredura de unidades mapeadas nas raízes da instalação (depth ≤ 2 em `.pf/.ini/.bat/.cmd/.txt/.cfg`) não encontrou configuração de caminho.
- Índice: 390 `.r` do corpus. Método: nome base `.p/.w` candidato + `MAIN <caminho>` embutido no `.r` (caminho de compilação, só leitura) + cobertura de nomes de procedure/function (com expansão de `.i` único). Classes: exato 187; sem caminho embutido 105; nomes não cobertos 86; caminho não encontrado 12; ambíguo 0.
- Harness: runner de validação fora do repo (evidências, não versionado), `function_gate.py` não alterado. Modo 3a: oráculo externo. Modo 3b: `RUN` ausente que existe no oráculo é injetado nos dois lados (texto idêntico, marcador `END PROCEDURE.`), rotulado `validated-with-oracle-dependency`.
- Resultados (procedures do gate v11 com oráculo exato, 74 `.r`): derivação 3a `same` 8 / dep 50; holdout 3a dep 22; 3b derivação `validated-with-oracle-dependency` 50 + `same` 8; holdout 3b `validated-with-oracle-dependency` 22. `DIFF` 0 em todos. `SAME` por chamada: 3a derivação 80, 3a holdout 0; 3b derivação 580, 3b holdout 220 (chamadas incluem procedures já validadas).
- Transições (stage 29 → 3b): derivação dep→validada 32, no-oracle→validada 18, no-oracle→same 2 (`calcula-linhas`), same→same 6; holdout dep→validada 15, no-oracle→validada 7.
- `pi-trata-state`: definida em 140 `.r`; recusada com `opcode 0x54/3` (ENTRY com 3 argumentos; decoder aceita só ENTRY/2). Sonda descartável (cópia em temp, não no produto) aceitou ENTRY/3: 140/140 recusam em `CASE first WHEN`. Próximo escopo proposto: ENTRY/3 + statement CASE; contagem de chamadores RUN: 138 `.r`.
- Contagem: 138 = procedures novas da Etapa 29 (todas não-SAME; 73 `dependency-not-decoded` + 65 `no-oracle`, conferido por cruzamento v10 r4 × v11). 157 = não-SAME no nível procedure no gate v11 = 138 novas + 19 antigas (17 `no-oracle`, 2 `dependency-not-decoded`). As 9 SAME pertencem às 28 antigas. Cruzamento v10/v11: 28 antigas decodificadas em v10 mantêm o mesmo comportamento; 0 perdidas; saída bruta em evidências.
- Verificações (estado final, após docs): suíte padrão `Ran 642 tests in 115.074s`, `OK (skipped=16)`, exit 0; opt-in `PROGRESS_R_EVIDENCE_GATE=1` `Ran 642 tests in 317.733s`, `OK (skipped=1)`, exit 0; `compileall` exit 0; `git diff --check` exit 0. Manifesto em `stage31-propath\manifest-stage31.txt`.
- Limites: 3b usa oráculo como dependência (não validada). Procedures com `{include}` e `CASE` não são extraídas pelo extrator de oráculo; contorno só no runner de validação. Holdout não é validação independente de regra. `SAME` compara valores de retorno e parâmetros, não mensagens: nas chamadas 3b derivação, 42 têm mensagens iguais e 538 são SAME sem mensagem em nenhum lado (holdout: 220 sem mensagens). Sem snapshot de mtime pré-varredura nas fontes de rede: prova de não-escrita parcial (300 entradas re-`stat` ok; 300 entradas de um compartilhamento com tamanho e mtime idênticos ao índice).
- Próximo escopo proposto: ENTRY/3 + statement CASE (`pi-trata-state`); 140/140 `.r` param em `CASE first WHEN` após ENTRY/3. Gate funcional geral não atingido.

## 2026-11-26 — stage/30-release-0.3.0 — publicada

- Release 0.3.0 preparada em `stage/30-release-0.3.0` (a partir de `dev`, HEAD `ba74a0f`) e publicada após veredito supervisor `APROVADO COM RESSALVAS` e autorização do usuário. Tag anotada `v0.3.0` em `main`; release marcada como latest, não prerelease.
- Correção B1 antes da publicação: `SHA256SUMS.txt` da release com somente `progress-r-inspector-setup.exe` e `progress-r-inspector.exe`, no formato da v0.2.1. Índice das 34 evidências renomeado para `evidence-index.txt`.
- Holdout-29: "0 SAME, 0 DIFF" significa nenhuma comparação comportamental, só decodificação e compilação.
- Versão 0.3.0 em `pyproject.toml`, `packaging/installer.iss` (AppVersion), `packaging/build_release.ps1` (default), `src/progress_decompiler/gui/main_window.py` (texto Sobre). Entradas históricas inalteradas.
- README.md e README.en.md: badges e seção "Release 0.3.0" com métricas v11 (166 procedures decodificadas no corpus; 882 SAME, 0 DIFF; 138 só compiladas; aviso HANDLE/WIDGET-HANDLE). Contagens de teste atualizadas para os logs finais (padrão 642, `OK (skipped=16)`; opt-in 642, `OK (skipped=1)`). README.en.md tinha contagens 613 de 0.2.0; atualizadas.
- Suítes: padrão `Ran 642 tests in 148.668s`, `OK (skipped=16)`, exit 0; opt-in `Ran 642 tests in 405.731s`, `OK (skipped=1)`, exit 0. Build via `packaging\build_release.ps1` passou (verify_release, PyInstaller, Inno Setup), exit 0.
- Smoke v11 (`referencias\dvcd17.r`, procedure `state-changed` com `HANDLE`): `.p` com `TYPE provenance` e `BEHAVIOUR`; JSON com `procedure_type_provenance`, `behaviour_evidence: none-for-rule`. Self-test do exe novo `pass`, exit 0.
- Homologação Windows Sandbox do instalador 0.3.0: `status: pass` (install, executable_present, self_test, gui_launch, uninstall, app_directory_removed). `wsb list --raw` vazio antes e depois.
- ProductVersion do `progress-r-inspector.exe` vazio: o build não grava recurso de versão (igual às releases anteriores). Não corrigido nesta etapa; pendência registrada.
- Evidências e hashes em `C:\Users\daniel_trajano\Documents\progress-r-evidence\release-0.3.0\` (`release-manifest.json`, `SHA256SUMS.txt` da release, `evidence-index.txt`, `RELEASE_NOTES.md`, `homologation\`).

## 2026-11-26 — stage/29-code-base — Etapa 29: decoder v11 (HANDLE, COM-HANDLE)

Pesquisa (rodada anterior, sem alteração de produto): 1123 procedures refusadas com `0 code base candidates`. Causa: `_proc_entries` chamava `tname` para tipo 10/14 dentro do scan de base; 469 falhavam por tipo, 492 eram np=0 com linha não batendo (não resolvido), 84+6 entradas com type-word/mode fora de padrão e 72 com base_ok=0.

Divisão congelada antes de ler oráculos: unidade = 390 `.r` do `gate-product-v10-r4`; chave = `casefold(caminho relativo a referencias/)`; derivação se `sha256(chave)[0] % 10 < 7`. Derivação 283, holdout 107. Hashes das listas: derivação `fe2abf8d1ba936b73268daae234e844bf632a0e0382807090045f191a1011533`, holdout `880350d77c8e52bbc5e2716f0f9448f2b3962824abd5848b0b8fb42e64ed15dc` (`split-manifest.json`).

Mapeamento de código 10 (derivação, oráculo só como rótulo): WIDGET-HANDLE 56, HANDLE 53, sem conflito de posição após teste sintético. Compilação controlada OpenEdge 12.2 (`compile-type-map\`, 48 procedures, 16 tipos × 3 posições): código 10 = HANDLE = WIDGET-HANDLE; código 14 = COM-HANDLE; códigos 1, 2, 3, 4, 5, 7 (RECID), 8 (RAW), 11 (MEMPTR), 13 (ROWID), 34, 39, 40, 41. Entradas de parâmetro de HANDLE e WIDGET-HANDLE byte-idênticas exceto slot/ponteiros (`s31-synthetic-entry-compare.out.txt`). Decisão do planner: código 10 → `HANDLE` marcado `equivalent`; código 14 → `COM-HANDLE` `unique-controlled`.

Mudanças (`src/progress_decompiler/function_decoder.py`): `TYPES` ganha 10 e 14; `procedure()` recusa tipo fora de `TYPES` antes do scan de base (`procedure X: unsupported data type N in parameter M`); `_infer_expr_type` recusa operando handle em qualquer operador exceto referência (`handle operand of opcode 0xN not supported`); defaults `?` para 10/14 (INITIAL ? omitido, valor não-`?` recusado em UNDO e NO-UNDO); `decode_procedures` acrescenta `type_provenance`. `function_gate.py`: vetor `?` para HANDLE/COM-HANDLE e regex de assinatura de função aceita os dois tipos. Limite de vetor: sem handle válido.

Evidência de INITIAL ?: controlled `hctrl.r`; variantes `ref_nu`/`ref_nu_init` e `ref_u`/`ref_u_init` produzem ABL idêntico e mesmo item de valor `?` (lista UNDO `('?',)`). Bytes do cabeçalho da lista UNDO diferem entre `ref_u` e `ref_u_init`; não explicado, registrado como limite.

Regra congelada: `expr-29/decode-rule-v11.py`, SHA-256 `42F6CA1E8D875E3909C399DD999F7A70747B2B51EA193A48749A5C59A986CEB2` (cópia do módulo com `RULE_SHA256` substituído por marcador de auto-referência). Constante no produto = esse SHA. Congelada antes dos gates.

Gates OpenEdge (driver `s45_gate29.py`, `oracle_filename` automático): corpus `gate-product-v11` (390 unidades): calls SAME 882, DIFF 0; 156 compilações `compiled`; comportamento: same 28 (inalterado), dependency-not-decoded 75, no-oracle 83. Holdout-29 (43 unidades com status alterado): calls 0, DIFF 0; 40 compilações `compiled`; comportamento: dependency-not-decoded 22, no-oracle 19.

Procedures decodificadas: 28 → 166. Derivação 24 → 122; holdout 4 → 44. Funções: 20 → 20 (derivação 19, holdout 1).

Cobertura comportamental real: as 138 novas não têm nenhum SAME. 65 são `no-oracle` (71 sem oráculo `unmatched`; 11 com oráculo sem extração de procedure). 73 são `dependency-not-decoded`, quase todas `state-changed` que chama `pi-trata-state`, recusada por opcode. Não há vetor de handle válido. A validação dessas procedures é só compilação OpenEdge.

Motivos antes/depois: `motivos-tabela.txt` (normalizado). `N code base candidates` 1123 → 657; `opcode NxNd/N` 173 → 484; `opcode NxN/N` 34 → 174; `unsupported data type N` 144 → 0; procedures decodificadas 0 → 138 novas. Cauda não resolvida: `unsupported statement record`, `condition handler layout`, `RUN target not exactly one`, `reference/ASSIGN outside function frame`.

Testes: `tests/test_function_decoder_v11.py` (tipos, equivalência, recusa upfront, fixture controlado opt-in); `tests/test_function_decoder.py` passa a validar regra congelada v11 (166 procedures). Suíte padrão: `Ran 639 tests`, `OK (skipped=15)`. Opt-in (`PROGRESS_R_EVIDENCE_GATE=1`, `PROGRESS_R_OPENEDGE_DLC=C:\Progress\DLC122`): `Ran 639 tests`, `OK (skipped=1)`, o skip é Sandbox (opt-in). Compileall e diff-check OK.

Limites: handles não validados comportamentalmente; INITIAL ? é default por documentação ABL e evidência decodificada, não prova de bytes idênticos em UNDO; procedures novas são compiláveis, não comparadas; funções não mudaram.

Rodada de correção 1 (supervisor reprovou). B1: `.p` emite, junto de cada procedure com `type_provenance` equivalente, `/* TYPE provenance: HANDLE equivalente a WIDGET-HANDLE (indistinguiveis no R-code); palavra-chave original nao recuperavel. */` (ASCII; `reconstruction.py`, `_type_provenance_comments`). Relatório: `metadata.procedure_type_provenance`. B2 (decisão do planner, opção a): classe `compilation-validated` mantida; cada procedure com `type_provenance` recebe `behaviour_evidence: "none-for-rule"` no relatório e `/* BEHAVIOUR: validacao apenas de compilacao; comportamento desta construcao nao foi comparado com o original. */` no `.p`. Procedures sem tipos de handle não recebem nem comentário nem campo. Testes: `tests/test_function_decoder_v11.py::ReconstructionProvenanceTests` (padrão) e `HandleReconstructionEvidenceTests` (opt-in, caminho decode → relatório sobre o `hctrl.r`). `function_decoder.py` e `function_gate.py` não mudaram nesta rodada; gates OpenEdge não foram repetidos.

Freeze (ponto 3): `freeze-byte-compare.out.txt` (script `s50_freeze_check.py`). Byte a byte NÃO é igual: o arquivo congelado foi escrito com LF e o `function_decoder.py` do produto está com CRLF (1291 CRLF). Após normalizar EOL, produto-com-marcador == congelado (71413 bytes); `RULE_SHA256` do produto == SHA-256 do congelado. Não re-congelado (holdout já executado). Decisão tomada: diferença de EOL (congelado LF, produto CRLF) aceita como não-lógica, sem re-freeze: re-congelar após o holdout invalidaria a ordem do freeze. Verificação reproduzível com `s50_freeze_check.py` (saída `freeze-byte-compare.out.txt`, SHA-256 `396BC3B3F8D77C2D3F3D5F8F74A5A0B642BD35DE0A7230B54788D1E8CBF72D7A`).

Critério das 43 unidades do holdout-29: unidades do split holdout (107) cujo status ou motivo de alguma procedure/função mudou em relação ao `gate-product-v10-r4` (`motivos-antes-depois.json`, `changed_units_full.holdout`). Holdout-29 mede só decodificação e compilação: 0 chamadas comparadas, porque as procedures afetadas não têm oráculo comparável ou têm dependência RUN não decodificada.

Testes dependentes de evidência local: `tests/test_function_decoder_v11.py` (classes `HandleControlledEvidenceTests` e `HandleReconstructionEvidenceTests`, linha ~70) lê `stage29-code-base\handle-controlled\hctrl.r` e só roda com `PROGRESS_R_EVIDENCE_GATE=1`.

Contagens finais: padrão `Ran 642 tests`, `OK (skipped=16)`; opt-in `Ran 642 tests`, `OK (skipped=1)` (skip = Sandbox).

## 2026-11-13 — stage/28-gui-usability — implementação inicial

- Objetivo: corrigir bloqueio em caminhos `C:\` e melhorar UX.
- Correção: criação temporária limitada a colisões; erro imediato em permissão negada; pré-checagem de saída; tela informa falha.
- UX: seletores de caminho, detecção OpenEdge, rótulos/tooltips e perfil removido da tela sem remover chave de config.
- Resultados finais substituídos por rodada de revisão; evidências válidas apenas na seção de rodada final abaixo.

## 2026-11-26 — stage/28-gui-usability — correção rodada 3

- Resultado DLC agora exige geração atual, além do caminho; sonda de saída usa mesma proteção.
- Testes automatizados cobrem A→B→A com worker antigo de A terminando antes do atual e worker B terminando após A atual.
- Suíte: `Ran 628 tests in 163.273s`; `OK (skipped=10)`. Compileall e `git diff --check` passaram.
- CLI literal `C:\`: exit 2 em 0.5834533 s; relatório/fonte ausentes antes e depois. CLI temp com `dvcr01.r`: exit 0 em 0.4417344 s.
- Build 0.2.1 passou; EXE self-test `pass`, exit 0 em 3.5227624 s; Sandbox passou, exit 0. Logs, timestamps e hashes no manifesto em `C:\Users\daniel_trajano\Documents\progress-r-evidence\release-0.2.1\`.
- Release v0.2.1 publicada após veredito supervisor `APROVADO COM RESSALVAS`: PR #93 merge em `dev` (`dc38a783f3995390bbc19bb67144a48ce622eb6c`), PR #94 merge em `main` (`974891571871c6dc6e3ef4807d2f84f8856ad00c`), tag anotada `v0.2.1`.
- Supervisor não reexecutou suíte, build ou Sandbox na rodada 3; métricas/logs acima são execução builder. 10 skips: 3 exigem `PROGRESS_R_EVIDENCE_GATE=1`; 2 function gate e 2 reconstrução exigem `PROGRESS_R_OPENEDGE_DLC`; 1 inspeção exige DLC configurado; 1 teste PowerShell opt-in omitido por instabilidade de limpeza temporária ao iniciar subprocesso PowerShell.
- CLI `C:\` termina com exit 2 esperado por falta de permissão, exibe diagnóstico claro e não cria arquivos. Release 0.2.1 cobre usabilidade GUI; produto segue inspetor estrutural/reconstrutor parcial, não decompilador geral.
- Release: `https://github.com/dtdias/decompiler-progress/releases/tag/v0.2.1`. Hashes/manifesto/SHA256SUMS em `C:\Users\daniel_trajano\Documents\progress-r-evidence\release-0.2.1\`.

## 2026-11-13 — stage/28-gui-usability — correções rodada 2

- Sonda exclusiva agora só remove arquivo criado pela chamada; colisão preserva conteúdo pré-existente.
- Sonda de saída e inspeção DLC movidas a worker Qt; campo DLC usa debounce e ignora resultado obsoleto; leitura de `version` limitada a 4 KiB.
- Parser aceita somente linha reconhecida `OpenEdge Release` ou `Progress ... Release` com versão pontuada.
- Escrita atômica diferencia permissão de outros erros de I/O; limpeza do temporário coberta por testes.
- Version files consultados: `OpenEdge Release 11.6.4`, `11.7.10`, `11.6` e `12.2.15`; `PROGRESS_OE_12.2.15_WIN_32` sem `version` na raiz.
- Métricas e evidências finais substituídas pela rodada 3 abaixo.

## 2026-11-13 — stage/27-release-0.2.0 — publicada

- Release 0.2.0 publicada.

## 2026-11-13 — stage/27-release-0.2.0 — preparação

- Preparação da release v0.2.0 em andamento; sem commit, tag ou publicação nesta fase. Evidências finais e manifestos em `C:\Users\daniel_trajano\Documents\progress-r-evidence\release-0.2.0\`.

## 2026-11-13 — stage/26-phase1-gate — gate atendido

- Arquivos: `docs/phase-1-verification.md`, `PROGRESSO.md`.
- Auditoria RF-01..08/RF-16 e MVP §11; alinhadas evidências atuais: detector informa assinatura 12.2; configuração CRLF coberta.
- Suíte atual: `Ran 613 tests in 153.238s`; `OK (skipped=10)`. Build release e allowlist passaram. EXE 45,942,277 bytes SHA-256 `a85e9e50bd9834e804a76bd58e14edc02b499ece76eef2d19886ced7d5c81176`; instalador 47,836,151 bytes SHA-256 `1737d1005b147f69e41912389cbaaf21621aeb60dfea4c0f3b9f495003aa7bdf`.
- Self-test EXE local: sintético, status pass, metadata, CP850. Retentativa Sandbox com timeout ferramenta 1,200,000 ms passou para instalador SHA-256 `1737d1005b147f69e41912389cbaaf21621aeb60dfea4c0f3b9f495003aa7bdf`; install/self-test/GUI/uninstall/diretório removido; validator exit 0. `homologation.json` SHA-256 `a6a0d4fe6e04022835036196e833c0cb2beb4acb5bec65cd2c25f0064ca8d152`.
- Gate Fase 1 atendido — auditoria supervisor: APROVADO COM RESSALVAS (2026-11-13). Ressalvas: Sandbox Windows 11 apenas/sem Win10; binários sem assinatura; sem CI limpa; cancelamento entre fases; codepage pode ser desconhecido; teste de repetibilidade pula sem corpus; imports PyInstaller ausentes são opcionais, sem cobertura comprovada de todo caminho. Descompilação funcional geral NÃO atingida; produto = inspetor/reconstrutor parcial.
- Evidência bruta e manifesto: `C:\Users\daniel_trajano\Documents\progress-r-evidence\phase1-homologation-20261113\`; detalhes/hash do manifesto listados no relatório final.
- Correção após REPROVADO (rodada 2): `tests/test_phase1_acceptance.py:192` executa `referencias/matador.r` em dois processos CLI, `PYTHONHASHSEED=1` e `2`; ambos confirmam 12 procedures. Compara JSON parseado/bytes e `.p` bytes/SHA-256; nenhum campo normalizado. Suíte completa: `Ran 613 tests in 153.238s`; `OK (skipped=10)`. Nenhum `src/` alterado; build/homologação vigentes.

## 2026-11-11 — stage/14-function-frames — derivação exploratória

84 compilações sintéticas, 14 casos × 2 perfis × 3 repetições, com mesmo
caminho de fonte CP850 e driver restrito a `COMPILE`, terminaram `compiled`.
Nenhum `.r` ou programa compilado foi executado e nenhum oráculo foi usado.
Os artefatos, identidades e hashes estão fora do repositório em
`%LOCALAPPDATA%/Temp/opencode/function-frames-14-1df85305f3/`:
`results.json` SHA-256
`4d2009441a17836328a158b24e290bd7695441d7ebc5632bcedc8f8b5c9421c5`;
`research-14.json` SHA-256
`f8a6931223021b77e7807fe026dc2fca57c4ec94aa294e0bbcbf29fa7692f748`.
Como estão em diretório temporário, esses artefatos podem ser removidos pelo
sistema. Os relatórios são derivação, não holdout.

`function_frames_research.research_function_frames` reporta regiões candidatas
A/B/C/cauda, ocorrências de `TXS\0`, trechos ASCII e candidatos exatos de 32
bytes, com offsets. Procura o padrão da região C até EOF quando C existe e,
caso contrário, da cauda até EOF. O padrão admite int32 variável e não prova
tipo, função proprietária, limite de instrução ou semântica de retorno. A
ferramenta não altera `segments.py`, relatório do produto ou `.p` documental.

| Caso | A tamanho | B tamanho | Candidatos int32 observados |
|---|---:|---:|---|
| `RETURN 1` / `RETURN 7` | 656 | 40 | 1 / 7 |
| `RETURN p` | 824 | 32 | nenhum |
| `RETURN p + 1` / `RETURN p * 2` | 824 | 80 | 1 / 2 |
| `IF p = ? THEN RETURN 1. RETURN 2.` | 888 | 144 | 1, 2 |
| `RETURN "x"` CHARACTER | 656 | 32 | nenhum |
| `RETURN 1.5` DECIMAL / `RETURN TRUE` LOGICAL | 656 | 40 | nenhum |
| duas / três funções INTEGER | 1088 / 1520 | 72 / 104 | 1, 7 / 1, 7, 9 |

Tamanhos e candidatos acima ocorreram nos dois perfis; os offsets variam. Em
normal com duas funções os candidatos estão em 1895 e 1927, enquanto o ponteiro
de cauda é 1954: o segundo candidato cruza esse limite. Logo, procurar apenas
em `[u32@0x50, EOF)` não cobre todos os candidatos no perfil normal. Os bytes
de B e os offsets completos constam do JSON externo; não foi estabelecida uma
tabela de entradas por função nem o significado de B.

Comparações byte a byte de A, apenas com tamanhos iguais e removendo variação
entre as três repetições, encontraram `ret1` vs `ret7`: 34 posições estáveis
em normal e 32 em MIN-SIZE; em MIN-SIZE todas estão em `A+79..110`. Para
`param` vs `add`, 34/32 posições, também `A+79..110` em MIN-SIZE; `add` vs
`mul`, 33/31. Essas posições não foram atribuídas a instruções: blocos de bytes
com aparência de hash ou metadados podem mudar. Casos A com tamanhos diferentes
não foram alinhados. Não há bloco por função, vínculo TXS/nome, assinatura,
índices, operadores ou saltos identificados. A hipótese de exatamente um
quadro do template por função é contradita por `RETURN p`, CHARACTER e `IF`.

Não foi congelada regra de corpos nem houve holdout: faltou uma hipótese capaz
de cobrir sequer a derivação. Nenhuma conclusão foi aplicada ao corpus ou
comparada com fontes-oráculo. O produto continua inspetor/reconstrutor parcial.

## 2026-11-11 — stage/13-rcode-coverage-map — pesquisa de cabeçalho

`coverage_map.build_coverage_map` classifica cada byte pela cobertura do parser,
registra IDs dos ranges e volatilidade entre repetições, e lista intervalos não
cobertos estáveis com prefixos hexadecimais. As repetições devem ter tamanho e
ranges verificados idênticos; a classificação de cabeçalho cobre apenas bytes
0–7 e 12–15 efetivamente lidos como tais por `segments.py`.

`header_research.decode_header_table` é um decodificador geométrico experimental
da tabela candidata de descritores do cabeçalho e lê a tabela em
`u32le@0x38 + 88`. Os oito u32 contíguos são descritores candidatos: offsets
`A`, `B`, `C`; repetição de `A`; tamanhos `A`, `B`, `C`; e contagem ainda sem
semântica comprovada. Retém também `u32le@0x50`, ponteiro de função desconhecida.
Impõe limites, ordenação, adjacência A/B, ausência de sobreposição e outros
checks; a partição resultante é apenas geométrica, não identifica o conteúdo dos
intervalos. Esses resultados têm confiança `hypothesis` e nunca são admitidos
por `segments.py`, cuja admissão não foi modificada. Nenhuma semântica de corpo
foi comprovada e não houve holdout. O módulo pode rejeitar formatos válidos desconhecidos.

Exemplos de sintéticos retidos, `A=456` em todos os exemplos abaixo:

| Perfil/caso | Tabela | B | C | tamanhos A/B/C | ponteiro 0x50 |
|---|---:|---:|---:|---|---:|
| normal zero | 240 | 680 | 688 | 224/8/208 | 896 |
| normal one | 256 | 1112 | 1163 | 656/40/264 | 1427 |
| normal two | 280 | 1544 | 1634 | 1088/72/328 | 1962 |
| MIN-SIZE zero | 112 | 680 | 0 | 224/8/0 | 688 |
| MIN-SIZE one | 112 | 1112 | 0 | 656/40/0 | 1163 |
| MIN-SIZE two | 112 | 1544 | 0 | 1088/72/0 | 1634 |

São exemplos de `derivation`; diretórios e nomes de fonte distintos afetam a
tabela e o tamanho C. Em `character`, tamanho B é 32 em vez de 40, mostrando
que `8 + 32*n` não é regra geral. `same-path-focused` com 0–3 funções e uma
procedure apresenta incremento de 432 em A e 32 em B nesses casos específicos;
isso não prova registros de função. `RETURN 1`/`RETURN 2` altera um byte em
`directory:43` relativo 247 no caso com procedure, mas isso tampouco identifica
limites de corpo.

Mapa exploratório de 76 células de derivation/same-path/same-path-focused,
incluindo todas as repetições disponíveis (duas em derivation e três em
same-path), sem erros das duas ferramentas: arquivo externo
`%USERPROFILE%/Documents/progress-r-evidence/function-records-20261111/coverage-map-13b.json`,
SHA-256 `f1b5f24c5af158e09a7afd6b904c467ca820d6b5915ca0b4961f76bea4fbaf77`.
Essas células são derivação, não holdout independente. Nenhuma regra de corpo
foi congelada ou testada em holdout; nenhum novo segmento ou decoder foi admitido.
REA abriu `_progres.exe` SHA-256
`96c98a49120c7b9c943f754f88f5e60353f088c5a9d977147d58bd5c324e7277`,
mas a busca de strings `r-code` terminou em `provider_timeout` após 330 s, sem
Evidence retornada. Nenhuma conclusão sobre o loader decorre dessa tentativa.

## 2026-11-11 — stage/12-procedure-targets — triagem lexical

- Ferramenta `--screen-procedure-targets OUTPUT_JSON --corpus referencias` examina
  somente pares identificados; fontes são oráculos de seleção, nunca insumo da
  reconstrução. Saída no corpus é recusada. Remove comentários aninhados e
  strings, identifica blocos e agrega indicadores conservadores de dependência.
- Resultado sobre 170 pares: 1.847 blocos, 237 sem indicadores; mapeamento dos
  237: zero `candidate`, zero `ambiguous`, 237 `unresolved`. Top 5 são corpos
  vazios e a união das construções é vazia. Contagem de pontos inclui o terminador
  de bloco e não constitui análise sintática ABL.
- Evidência externa `progress-r-evidence/procedure-targets-20261111/screen-v2.json`,
  SHA-256 `5664a8eae37f5304d93c6e56bab321133819755c91911b82a4184669bd906a90`.
  O filtro usa allowlist, rejeita nomes desconhecidos, includes e referências
  ambíguas; pode rejeitar blocos seguros e não prova ausência de dependência.
  Não resolve preprocessamento, codepage de entrada, identificadores globais
  complexos ou limites de corpo em R-code. Links são evidência estrutural, não
  prova de corpo nem de descompilação funcional.

## 2026-11-11 — stage/11-corpus-profile — perfis e seleção parcial

- Compiladores locais 12.2.15.1509, 11.7.10.2067 e 11.6.4.1442 compilaram
  fonte sintético CP850 controlado; 12.2 também em MIN-SIZE. Duas repetições
  por perfil. Não foram compilados fontes do corpus nem executados arquivos R-code.
- Regra congelada antes do holdout: offset 16, três bytes: `0c020f`, `0b070a`,
  `0b0604`, respectivamente. SHA-256
  `01426ba1f7b45b42f593080c07282a77fd98e59de1553f0ee2f26e4ade87f982`.
  Holdout sintético distinto passou nos quatro perfis de compilação; 12.2 normal e
  MIN-SIZE compartilham assinatura. Trata-se de correspondência de cabeçalho, não
  prova de autoria, versão exata de compilação ou codepage.
- Corpus: 445 correspondências a `0c020f`, 170 pares; decoder ASSIGN aceitou zero.
  Fontes pareados usados somente como oráculo de seleção. Triagem lexical sinalizou
  `FOR EACH`, `FIND`, `BUFFER` ou `QUERY` em todos os 170 pares; classificação de
  dependência de banco e includes não foi comprovada pela triagem. Seleção de
  programa inteiro bloqueada pelos indicadores lexicais de banco/include; nenhum
  alvo foi aprovado como independente. Ranking é apenas triagem, não lista de
  candidatos viáveis.
- Evidências externas: `progress-r-evidence/corpus-profile-20261111/`;
  `corpus-screen.json` SHA-256
  `38ea93625bfe40201fb9dc4de7c9081584c7bf737dbf3086f9ebf8ddf5be6752`.
  A análise lexical não substitui parser ABL nem resolução de dependências.

Arquivado de PROGRESSO.md §10 em 2026-11-10 (conteúdo inalterado). Estado atual: PROGRESSO.md §1.

### 2026-11-10 — stage/9-desktop-compilation

- CLI: `--line-ending` sobrepõe a configuração para relatório e saída `.p`; opções inválidas são recusadas pelo argparse.
- Desktop: campos DLC e WRKDIR e seleção de fim de linha persistidos; o worker encaminha `OpenEdgeConfig` apenas quando os três caminhos estão preenchidos.
- Arquivos: `src/progress_decompiler/cli.py`, `gui/main_window.py`, `gui/workers.py`, `tests/test_reconstruction.py`, `tests/test_gui_smoke.py` e `tests/test_workers.py`.
- Testes: suíte completa `Ran 427 tests in 99.042s`, `OK (skipped=1)`; testes direcionados anteriores `Ran 32 tests in 0.395s`, `OK`. A compilação usa fixture sintética e compilador falso; nenhum OpenEdge real foi executado. GUI verificada apenas offscreen.

### 2026-11-02 — dev

- Objetivo: criar este registro e executar primeiro item pendente da seção 4.
- Arquivos alterados: `PROGRESSO.md`, `src/progress_decompiler/segments.py`,
  `tests/test_segments.py`.
- Implementação: diretório compacto usa exatamente a contagem validada;
  scanner não-consumido pós-diretório não adiciona registros.
- Testes: `python -m unittest discover -s tests -p "test_*.py" -v` — 127/127;
  `python -m compileall -q src tests packaging` — passou;
  `git diff --check` — passou.
- Evidência corpus: 12 arquivos `.r`, 12 tabelas
  `fixed_segment_header_v1`, 132 registros estruturais.
- Commit/PR: nenhum; proibido nesta sessão pelo usuário.
- Limitações: parser normal fixed ainda usa scanner legado; opcode permanece
  `not_identified`; reconstrução, IR e `.p` funcional permanecem bloqueados.
- Próxima ação: validar campos/proveniência das tabelas e ranges, ou seguir
  para reanálise dos artefatos ASSIGN sem recompilar matriz desnecessariamente.

### 2026-11-02 — dev — segunda entrega

- Objetivo: executar etapa de fixtures e cobrir caminhos compactos direto/scanner.
- Auditoria: payloads existentes tinham tamanhos exatos; nenhum slice encolhia
  `bytearray`. Guard `_write_exact` adicionado para impedir regressão.
- Arquivos alterados: `PROGRESSO.md`, `tests/test_segments.py`.
- Cobertura: caminho direto e varredura compacta provam consumo exato de
  `directory_count`; entrada válida extra após diretório não entra em `segments`.
- Testes: `tests.test_segments` — 18/18;
  suíte completa — 128/128;
  `python -m compileall -q src tests packaging` — passou;
  `git diff --check` — passou.
- Commit/PR: nenhum; proibido nesta sessão pelo usuário.
- Limitações: scanner legado de tabelas fixed normais continua pendente;
  proveniência de campos ainda não implementada; opcode continua
  `not_identified`.
- Próxima ação: testar contagens-limite/truncamento e registrar proveniência
  dos campos binários antes de reanalisar ASSIGN.

### 2026-11-02 — dev — terceira entrega

- Objetivo: corrigir fixtures compactas com falha isolada.
- Arquivos alterados: `PROGRESSO.md`, `tests/test_segments.py`.
- Correção: diretório de duas entradas agora termina antes de texto/debug;
  payloads inválidos não falham por sobreposição acidental da tabela.
- Asserts agora exigem diagnóstico exato
  `compact_min_size_segment_header_v1 rejected: directory incomplete or overlapping`.
- Testes: `tests.test_segments` — 18/18;
  suíte completa — 128/128;
  `python -m compileall -q src tests packaging` — passou;
  `git diff --check` — passou.
- Commit/PR: nenhum; proibido nesta sessão pelo usuário.
- Limitações: contagens-limite, truncamento e proveniência de campos ainda
  pendentes; opcode continua `not_identified`.

### 2026-11-02 — dev — quarta entrega

- Objetivo: cobrir limites físicos e lógicos do diretório compacto.
- Arquivos alterados: `PROGRESSO.md`, `tests/test_segments.py`.
- Cobertura: contagens `0`, `64` e `65`; diretório truncado; payload terminando
  exatamente no EOF; payload além do EOF; diretório além da janela legada.
- Testes: `tests.test_segments` — 25/25;
  suíte completa — 135/135;
  `python -m compileall -q src tests packaging` — passou;
  `git diff --check` — passou.
- Commit/PR: nenhum; proibido nesta sessão pelo usuário.
- Limitações: scanner legado de tabelas fixed normais continua pendente;
  proveniência de campos ainda não implementada; opcode continua
  `not_identified`.
- Próxima ação: registrar offsets dos campos binários e endurecer o scanner
  fixed legado antes de reanalisar ASSIGN.

### 2026-11-02 — dev — quinta entrega

- Objetivo: registrar proveniência de campos e endurecer o scanner fixed legado.
- Arquivos alterados: `PROGRESSO.md`, `src/progress_decompiler/segments.py`,
  `tests/test_segments.py`.
- Implementação: `SegmentRecord` e `VerifiedSegmentRange` agora carregam
  `source_field_offsets`; `FixedSegmentTable` carrega `table_offset`.
  O scanner rejeita IDs duplicados, ranges sobrepostos e ranges que atingem
  texto/debug/init ou a própria tabela.
- Testes: `tests.test_segments` — 27/27;
  suíte completa — 137/137;
  `python -m compileall -q src tests packaging` — passou;
  `git diff --check` — passou.
- Commit/PR: nenhum; proibido nesta sessão pelo usuário.
- Limitações: ambiguidade entre candidato direto e candidatos de varredura
  ainda pendente; campos desconhecidos do cabeçalho normal permanecem sem
  interpretação; opcode continua `not_identified`.
- Próxima ação: testar conflito entre candidatos e documentar explicitamente
  campos normais ainda desconhecidos.

### 2026-11-02 — dev — sexta entrega

- Objetivo: validar política de candidatos e reanalisar o relatório retido sem
  recompilar a matriz ASSIGN.
- Arquivos alterados: `PROGRESSO.md`, `docs/format-observations.md`,
  `src/progress_decompiler/segments.py`, `tests/test_segments.py`.
- Política: tabela compacta apontada explicitamente pelo cabeçalho vence
  candidatos de fallback; múltiplos candidatos de fallback deixam o resultado
  ambíguo e sem ranges admitidos.
- Reanálise: SHA-256 do relatório confere
  `ffc58a8e6fa5f989f1cd46660271c43ee65f1a6821ae595e3b905a5041271a31`;
  evidência recomputada coincide com a armazenada; 280/280 observações;
  14 casos por modo; 12 comparações por modo; 12 comparações segmentares por
  modo; apenas `procedure` e `operand` sobrevivem entre perfis; resultado
  permanece `inconclusive`, opcode `not_identified`.
- Testes: `tests.test_segments` — 29/29;
  suíte completa — 139/139;
  `python -m compileall -q src tests packaging` — passou;
  `git diff --check` — passou.
- Commit/PR: nenhum; proibido nesta sessão pelo usuário.
- Limitações: diferenças permanecem candidatas não semânticas; nenhum opcode,
  limite de instrução ou corpo de procedure foi identificado.
- Próxima ação: escolher experimento discriminante mínimo para separar frame,
  opcode e operandos sem recompilar matriz já retida.

### 2026-11-02 — dev — sétima entrega

- Objetivo: executar auditoria de ranges e revalidar artefatos retidos.
- Arquivos alterados: `PROGRESSO.md`, `tests/test_segments.py`.
- Auditoria: causas legacy separadas para ID duplicado, payload sobreposto e
  payload sobre texto/debug/init/tabela.
- Revalidação: relatório e hashes confirmados; 280/280 R-code válidos;
  1.120/1.120 sidecars válidos; 140 tabelas fixed e 140 compactas;
  zero divergência estrutural após remover somente campos novos de proveniência.
- Testes: `tests.test_segments` — 30/30;
  suíte completa — 140/140;
  `python -m compileall -q src tests packaging` — passou;
  `git diff --check` — passou.
- Commit/PR: nenhum; proibido nesta sessão pelo usuário.
- Limitações: opcode, limite de instrução e corpo de procedure continuam
  `not_identified`; reconstrução permanece bloqueada.
- Próxima ação: executar experimento discriminante mínimo ou análise REA
  focalizada no leitor/dispatch R-code.

### 2026-11-02 — stage/0-segment-evidence — oitava entrega

- Objetivo: fechar a auditoria de ranges e validar o parser endurecido contra a
  evidência durável sem recompilar a matriz.
- Parser: diretórios normais aceitam IDs repetidos quando os payloads são
  distintos; `verified_segment_ranges()` qualifica ocorrências repetidas como
  `directory:<id>:<occurrence>`; overlaps plausíveis geram diagnóstico; zeros
  e terminadores inválidos não geram falso positivo.
- Corpus: 12 arquivos `.r`, 132 registros; IDs repetidos somente em
  `dvcd24a.r`, `dvft14a.r`, `dvmk02a.r` e `dvwm05a.r`, todos com ID `43`;
  `verified_segment_ranges()` passou para todos; zero diagnóstico.
- Revalidação durável: relatório SHA-256 confere
  `ffc58a8e6fa5f989f1cd46660271c43ee65f1a6821ae595e3b905a5041271a31`;
  280/280 R-code, 1.120/1.120 sidecars e evidências segmentares conferem;
  140 normal + 140 MIN-SIZE; zero divergência após remover somente campos
  novos de proveniência.
- Testes: `tests.test_segments` — 30/30; suíte completa — 140/140;
  `python -m compileall -q src tests packaging` — passou;
  `git diff --check` — passou.
- Commit/PR: nenhum; proibido nesta sessão pelo usuário.
- Limitações: opcode, limite de instrução e corpo de procedure continuam
  `not_identified`; reconstrução permanece bloqueada.
- Próxima ação: experimento discriminante mínimo ou análise REA focalizada no
  leitor/dispatch R-code.

### 2026-11-02 — stage/0-segment-evidence — nona entrega

- Objetivo: executar battery de construções com retenção durável e obter
  segmento `action_code` por controle fixo de procedure.
- Arquivos alterados: `src/progress_decompiler/openedge.py`,
  `src/progress_decompiler/samples.py`,
  `src/progress_decompiler/retained_evidence.py`,
  `src/progress_decompiler/opcode_battery.py`, `src/progress_decompiler/cli.py`,
  testes e documentação.
- Battery v4: 11 construções, 44/44 compilações, 44/44 retenções, análise
  `complete: true`; 45 classificações sem candidato, 11 observadas.
- Resultado: um candidato em `directory:1` para `REPEAT loop`,
  `removed_hex=02`, `added_hex=03`, com âncora única em todos os pares.
  Isso ainda é diferencial segmentar, não opcode ou semântica.
- Admission: hash/tamanho, evidência ausente/divergente, repetição inesperada,
  inventário incompatível e caminho duplicado não entram na derivação.
- Testes: suíte completa — 151/151; compileall — passou; diff check — passou.
- Commit/PR: nenhum; proibido nesta sessão.
- Limitações: sem holdout independente para o candidato; decoder, IR e
  reconstrução continuam bloqueados.
- Próxima ação: congelar somente hipótese de localização, criar holdout
  independente e testar se o byte diferencial acompanha construções distintas.

### 2026-11-02 — stage/0-segment-evidence — décima entrega

- Objetivo: congelar candidato V4 e validar holdout independente com controles.
- Implementação: regras de freeze/holdout em
  `src/progress_decompiler/opcode_battery.py`; battery customizável em
  `src/progress_decompiler/samples.py` e `src/progress_decompiler/openedge.py`;
  CLI para freeze, compilação e validação.
- Holdout: 3 experimentos, 12/12 compilações, 12/12 retenções; alvo
  `repeat_loop_holdout` reproduziu `directory:1`, spans `21..22`/`53..54` e
  `02 -> 03`; controles de comentário/nome produziram zero candidatos de
  `action_code`.
- Decisão: subgate de shape aberto; decoder gate permanece bloqueado.
- Testes: suíte completa — 154/154; compileall — passou; diff check — passou.
- Commit/PR: nenhum; proibido nesta sessão.
- Próxima ação: provar limite de instrução/operandos antes de qualquer decoder.

### 2026-11-02 — stage/0-segment-evidence — décima primeira entrega

- Objetivo: testar multiplicidade, corpo e opção de cabeçalho de `REPEAT` sem
  promover diferenças a opcode.
- Implementação: matriz `OPCODE_BOUNDARY_HOLDOUT_EXPERIMENTS`, runner retido e
  flag `--run-openedge-opcode-boundary-holdout`.
- Resultado: 5 experimentos, 20/20 compilações, 20/20 retenções. A variante de
  dois `REPEAT` gerou um candidato `03 -> 04` em `directory:1`; a troca de
  `LEAVE`/`NEXT` e a opção `ON ERROR` não geraram candidato em `directory:1`.
  Controle de nome com comprimentos diferentes gerou candidato próprio, logo
  não serve como controle semântico limpo.
- Repetição v2: 6 experimentos, 24/24 compilações, 24/24 retenções. O passo de
  dois para três `REPEAT` gerou `04 -> 05` em `directory:1`, span `77..78`.
  A progressão é compatível com uma contagem observada, mas não identifica
  largura, instrução ou operando.
- Decisão: evidência exploratória; nenhum novo candidato congelado e nenhum
  avanço do decoder gate.
- Testes: `tests.test_samples` + `tests.test_openedge` — 25/25; compileall —
  passou; suíte completa — 156/156.

### 2026-11-02 — stage/0-segment-evidence — décima segunda entrega

- Objetivo: endurecer a validação do freeze/holdout sem promover shape a opcode.
- Implementação: freeze v2 registra tamanho/hash da análise; validação v2
  reabre e recalcula derivação e holdout a partir dos artefatos retidos, confere
  manifesto/fontes por SHA-256, raízes disjuntas, hash externo da regra, âncora
  completa do candidato e hash do compilador.
- Reutilização da análise/artefatos de derivação como holdout é rejeitada e tem
  regressão automatizada.
- Evidência v2 estrita: `status=inconclusive`, `candidate_gate=closed`,
  `decoder_gate=blocked`; holdout diverge em `anchor.after_hex` (`14` versus
  `11`).
- Testes: `test_opcode_battery` — 13/13; suíte completa — 162/162;
  compileall — passou; diff check — passou.
  compileall — passou; diff check — passou.
- Commit/PR: nenhum; proibido nesta sessão.
- Limitação: continua provado somente um shape de bytes no perfil OpenEdge
  estudado; limites de instrução, operandos, opcode e reconstrução permanecem
  desconhecidos.
- Commit/PR: nenhum; proibido nesta sessão.
- Próxima ação: manter `02 -> 03` como shape de perfil; provar limite de
  instrução e operandos antes de decoder.

### 2026-11-02 — stage/0-segment-evidence — décima terceira entrega

- Objetivo: corrigir holdout estrito sem relaxar comparação de âncora.
- Causa: nome de arquivo do holdout adicionava 8 bytes ao layout compilado;
  comentário e nome de procedure também podiam alterar metadados.
- Correção: `ControlledExperiment.source_stem` mantém `repeat_loop.p` em ambos
  os perfis; holdout mantém prefixo/nome e varia keyword case após corpo-alvo.
- Resultado: 3 experimentos, 12/12 compilações, 12/12 retenções; spans,
  bytes, âncora completa e controles coincidiram.
- Validação: `status=pass`, `candidate_gate=open`, `decoder_gate=blocked`.
- Testes: suíte completa — 162/162; compileall — passou; diff check — passou.
- Commit/PR: nenhum; proibido nesta sessão.

### 2026-11-03 — stage/0-segment-evidence — décima quarta entrega

- Objetivo: separar contagem de layout com holdout alinhado, sem recompilar
  matriz ampla.
- Implementação: novas matrizes/runners `opcode-count-aligned`, mantendo
  procedure name, source stem e comentário idênticos entre fases; fontes dos
  quatro casos permanecem distintas por SHA-256.
- Resultado: derivação `REPEAT 1 -> 2` e holdout disjunto `REPEAT 3 -> 4`;
  8/8 compilações e retenções; zero erros de admissão.
- Derivação: `directory:1`, `77..78`, `03 -> 04`.
- Holdout: `directory:1`, `69..70`, `05 -> 06`.
- Ranges começam em `1400`; tamanho `action_code` cresce
  `600 -> 912 -> 1224 -> 1536`; campos da tabela também mudam.
- Decisão corrigida: nome/stem/comentário controlados, mas source path e
  `PROPATH` diferiram; shape local não prova causalidade da contagem. Opcode,
  largura, operandos e decoder continuam desconhecidos.
- Testes focados: 34/34; suíte completa: 170/170; compileall e diff check
  passaram.
- Commit/PR: alteração local não commitada.
- Próxima ação: mapear identidade por campos/ranges estruturais; não usar span
  local como opcode candidate.

### 2026-11-03 — stage/0-segment-evidence — décima quinta entrega

- Objetivo: revalidar ASSIGN retido e escolher menor holdout admissível.
- Revalidação sem compilação: 280/280 R-code, 1.120/1.120 sidecars, 280 mapas
  observados, zero erro; comparações normal/MIN-SIZE coincidiram.
- Hipótese de frame: `inconclusive`; eixos `procedure` e `operand` suportados;
  zero candidato em `directory:1` action code.
- Holdout operand congelado: 20/20 previsões coincidentes, perfil/hash de fonte
  válidos; resultado limitado a referências candidatas.
- Decisão: não recompilar matriz ASSIGN ampla; opcode, limites e corpo ainda
  desconhecidos.
- Testes: suíte completa 170/170; compileall e diff check passaram.
- Commit/PR: alterações locais não commitadas.
- Próxima ação: mapear candidato por campos/ranges ou fechar Fase 0 como
  inspector/partial reconstructor; decoder não autorizado.

### 2026-11-03 — stage/0-segment-evidence — décima sexta entrega

- Objetivo: separar count de source path antes de promover qualquer shape.
- Implementação: `compile_identity` agora retém source/driver/compiler hashes,
  modo, flags, `PROPATH`, DLC, WRKDIR e o cwd efetivo `attempt-*` por compilação.
- Matriz: `2 counts × 2 roots × 2 repeats = 8` compilações normais; 8/8
  aceitas e retidas. Mesmo count em roots distintos; counts distintas no mesmo
  caminho por root.
- Derivação: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-path-matrix-normal-v1-report.json`;
  SHA-256 `bead71c392e83edba1eec463d38eae3b5eeafb33f5d79c9e6d4f3a6bcf853dab`.
- Holdout disjunto: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-path-matrix-holdout-normal-v1-report.json`;
  SHA-256 `ee49890eb7277a3851ce7e0fb1f6c9a16c487c94df27c5edb9d3b51d47ee9814`.
- Validações de identidade: derivação `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-path-matrix-normal-v1-validation.json`,
  SHA-256 `1e8e117f144cf46f014375fde161fab681a80cd43f5eb4d264779d8ce5b9f18d`;
  holdout `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-path-matrix-holdout-normal-v1-validation.json`,
  SHA-256 `903fabc761139105e199085a87c413820a134276332fb000913aa72a277d2b9d`;
  ambos `status=pass`.
- Repetições têm volatilidade exata, não hashes idênticos; análise mascarou
  somente spans observados. As quatro comparações estáveis tiveram suporte
  `4/4`: count e path alteraram bytes candidatos.
- Decisão: confound de path permanece demonstrado, não resolvido; nenhum byte
  promovido a opcode. Gates de shape permanecem profile-scoped; decoder/IR
  continuam bloqueados.
- Commit/PR: alterações locais não commitadas.
- Holdout 3→4 repetiu o desenho em roots novos; controle count/path passou a
  validação, mas isso continua sendo diferencial estrutural, não previsão de
  opcode.
- Validator CLI adicionado: `--validate-opcode-count-path-matrix`; verifica
  identidade de compilação, hashes, roots, `PROPATH`, slots e artifacts sem
  interpretar opcode.
- Validator endurecido contra schema, células/slots extras, paths escapados,
  source snapshots e artifacts adulterados.
- Validator também exige repeats distintos `{1,2}`, labels consistentes por célula
  e cwd de processo distinto entre repeats.
- Matriz `MIN-SIZE` executada com compile mode explícito: 8/8 aceitas, 4/4
  comparações count/path suportadas. Report:
  `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-path-matrix-min-size-v1-report.json`,
  SHA-256 `10d04ce855d989cf37b33ea23701449d897f9529f15f2faef112da28d63da715`.
- Validação `MIN-SIZE`: `C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-path-matrix-min-size-v1-validation-v2.json`,
  SHA-256 `280814f83ee0baea436748a540dad10fef3424d5e7dc183d8283168c4e81b464`,
  `status=pass`. Candidatos diferem do perfil normal; sem regra cross-profile.
- Auditoria segment-local: candidatos normal/MIN-SIZE/holdout caíram somente em
  `fixed:text` ou bytes sem cobertura; zero em `directory:43`, segmento de
  procedure verificado. Matriz count/path não localizou corpo de instrução.
- Auditoria temporal: candidato normal em `[4,5)` coincide com o primeiro byte
  de `RCodeHeader.timestamp`, campo little-endian `[4,8)`. Valores variaram
  `59/5a/5b/5c/5d` em normal/holdout e `e2/e3/e4` em `MIN-SIZE`; classificado
  como metadata temporal, não path nem opcode. Demais candidatos continuam
  diferenciais de layout sem semântica.
- Revalidação ASSIGN v3 consulta todas as inventories de range por caso; divergência
  vira `ambiguous`, sem usar apenas o primeiro repeat. Resultado: 2 candidatos em
  `directory:43`, 2 em `fixed:text`, 3 uncovered, zero em `directory:1`.
- Testes: suíte completa 176/176; compileall e diff check passaram.
- Próxima ação: congelar regra de limite/operandos, não byte local; depois prova
  independente de limites/operandos. Não abrir decoder por correlação.

### 2026-11-03 — stage/0-assign-provenance — auditoria fail-closed

- Objetivo: sincronizar estado e impedir que contrato/artefato inválido alimente
  análise de candidato.
- Arquivos: `PROGRESSO.md`, `docs/opcode-proof-investigation.md`,
  `src/progress_decompiler/retained_evidence.py`,
  `tests/test_retained_evidence.py`, além das alterações bilaterais já locais
  em `assign_instruction_hypothesis.py` e seu teste.
- Implementação: contrato inválido agora admite zero observações; cobertos
  `slot_id`, coordenadas inesperadas, caso ausente, sidecar ausente/adulterado,
  evidência segmentar ausente, hash R-code e duplicata de slot.
- Evidência: revalidação v9 em
  `C:\Users\DANIEL~1\Documents\progress-r-evidence\assign-instruction-segmented-20261102-v4-revalidation-v9.json`;
  SHA-256 `42ef13fe94feb90982445625636f9ab7404283110f32fdcba7b1270a81e0ac78`;
  `complete=true`, `280/280` admitidos, `1.120/1.120` sidecars, zero erros.
- Testes: `190/190`; `python -m compileall -q src tests packaging`;
  `git diff --check`.
- Commit/PR: nenhum; não solicitado.
- Limitações: opcode, limites, operand binding, decoder, IR e `.p` funcional
  continuam bloqueados; bytes `70↔00` em `directory:43` não provam semântica.
- Próxima ação: corroborar leitor/intérprete ou fechar Fase 0 como
  `inspector/partial reconstructor`; não abrir decoder por correlação local.

### 2026-11-03 — stage/0-procedure-code-links — auditoria estrutural

- Implementação: `ProcedureRecord` preserva `record_start`, `record_end` e
  `raw_hex`; `binary_diff` usa spans parser-provided, sem reconstruir `PROC `.
- API: `procedure_code_link_v1` admite apenas ranges verificados; anchors exigem
  nome exato delimitado. Prefixos, bytes adulterados, overlap e provenance
  inválida falham fechados.
- Relatório: `procedure_code_links` incluído na inspeção metadata-only.
- Auditoria: `C:\Users\DANIEL~1\Documents\progress-r-evidence\assign-instruction-segmented-20261102-v4-procedure-links-v1.json`;
  SHA-256 `2d97b38337c4f0b5fbb90464edad2d3ebf25acb7d2f7a31d3de7fa892f48e2de`.
- Resultado: `280/280` slots admitidos; `280` links candidate em
  `directory:43`; zero opcode/body claim.
- Testes desta etapa: `204/204`; sem commit/PR.

### 2026-11-03 — stage/0-procedure-link-admission — contrato de slots

- Auditoria agora reutiliza `_declared_observation_contract` para validar
  coordenadas, `slot_id`, slots inesperados, duplicatas e slots ausentes.
- Runs rejeitados por hash/tamanho, path ou tabela ausente permanecem no
  relatório com diagnóstico, mas não entram em contadores de coverage.
- Fixtures cobrem matriz vazia, slot ausente, duplicata, hash, tamanho, path e
  tabela fixa ausente.
- Auditoria real: `C:\Users\DANIEL~1\AppData\Local\Temp\opencode\procedure-link-audit-admission-20261103.json`;
  SHA-256 `41c8511616db026ba211ac651056ca9d1c0a700fc0679c997a784a36c7d22856`.
- Resultado: contrato `declared`, `280/280` esperados/verificados/admitidos,
  `0` rejeitados; coverage somente de runs admitidos.
- Testes: `208/208`, incluindo execução offscreen equivalente ao F5; gate
  permanece metadata-only.

### 2026-11-03 — stage/0-link-contract-invalid — fail-closed

- Contrato declarado inválido agora força `run_valid=False`; runs podem ser
  diagnosticados, mas nunca admitidos nem contabilizados em coverage.
- Teste regressivo cobre contrato com `modes` duplicado, erro global e erro
  por-slot, `0` admission e coverage vazia.
- Auditoria válida permanece idêntica: contrato `declared`, `280/280` admitidos,
  `0` rejeitados; SHA `41c8511616db026ba211ac651056ca9d1c0a700fc0679c997a784a36c7d22856`.
- Testes: `209/209`; execução offscreen, `compileall` e `git diff --check` OK.

### 2026-11-03 — probe nativo limitado e smoke de pacote

- REA reabriu `_progres.exe` com Ghidra `12.1.4` sem executar o alvo; overview,
  instrução `0x00a1333b` e função `0x00a130f0` expiraram com `MCP error -32001`.
  Sessão fechada; nenhuma evidência nativa nova ou claim semântico foi criado.
- `packaging/verify_release.py` aprovou o manifest allowlist.
- PyInstaller `6.13.0` gerou `dist/progress-r-inspector.exe`; o processo abriu por
  5 segundos no Windows atual e foi encerrado pelo harness.
- Inno Setup não está instalado neste host; instalador não foi regenerado nesta
  etapa. Homologação em Windows limpo continua pendente.
- Gate oficial permanece `metadata-only`; decoder, IR, opcode e `.p` continuam
   bloqueados.

### 2026-11-04 — stage/0-assign-path — controle de source path

- Objetivo: retirar o caminho absoluto da fonte como variável entre os lados de
  cada diferencial ASSIGN, sem promover bytes a opcode.
- Implementação: `write_assign_instruction_path_matrix`, runners derivation e
  holdout em `openedge.py`, validação fail-closed e flags CLI dedicadas.
- Cada par usa o mesmo caminho absoluto `program.p` e o mesmo `PROPATH`; as
  fontes têm hashes distintos. CWD e `-T` permanecem isolados por lado e por
  retry, com identidade completa registrada.
- Derivação: `C:\Users\DANIEL~1\AppData\Local\Temp\opencode\assign-instruction-path-20261104-derivation-report.json`;
  SHA-256 `212fd221c24550c88b2f078b94ece4d6001d518c6533a68a9d1f452760b24596`.
- Validação derivation:
  `C:\Users\DANIEL~1\AppData\Local\Temp\opencode\assign-instruction-path-20261104-derivation-validation-current.json`;
  SHA-256 `7fe0512d944bc46eec627294815b9c432e84a52a3967aaaa713fd904763fffb9`;
  `status=pass`, `errors=[]`.
- Holdout disjunto: `C:\Users\DANIEL~1\AppData\Local\Temp\opencode\assign-instruction-path-20261104-holdout-report.json`;
  SHA-256 `29a869e905fac9f21db99e8a6b1a3bc3bffc6d3852c2699fd0ac2901203ced96`.
- Validação holdout:
  `C:\Users\DANIEL~1\AppData\Local\Temp\opencode\assign-instruction-path-20261104-holdout-validation-current.json`;
  SHA-256 `323575c8c02cdaff3959b75aab53df0b58acc49e2efcc83794d3605cf2eb9d69`;
  `status=pass`, `errors=[]`.
- Cada fase tem quatro comparações (`procedure`, `order`, `operand`, `target`),
  dois perfis, cinco repeats em dois batches, R-code/sidecars/ranges retidos e
  `160/160` observações aceitas.
- Validator também revalida os quatro sidecars por path, tamanho e SHA-256;
  fixture de adulteração falha fechado como `inconclusive`.
- Um experimento mais forte tentou compartilhar CWD entre os lados, mas o
  OpenEdge retornou erro `354` por reutilização de estado temporário. A variante
  não foi admitida; o desenho canônico mantém CWD distinto e explícito.
- Decisão: o experimento remove source path e `PROPATH` como variáveis do par,
  mas continua evidência estrutural/layout. Não identifica limite de instrução,
  opcode, operandos ou corpo de procedure; decoder/IR permanecem bloqueados.
- Testes: suíte completa `220/220`; `python -m compileall -q src` e
  `git diff --check` passaram.
- Commit/PR: nenhum; alterações locais permanecem não commitadas.

### 2026-11-04 — stage/0-assign-path-admission — validator fail-closed

- Objetivo: impedir admissão da matriz sem bytes retidos, slots canônicos,
  identidade de toolchain e ranges segmentares recalculados.
- Validator agora exige `artifact_root` para `status=pass`; JSON inválido ou
  raiz JSON incorreta retorna `inconclusive` com diagnóstico estável.
- Schema validado: fase, manifest, perfis, fingerprint, hashes de toolchain,
  `repeats=5`, `batches=2`, conjunto exato de `slot_id` e contagem de runs.
- Cada par agora compara driver, compiler, DLC, WRKDIR, flags e modo; CWD deve
  continuar distinto. Source path e `PROPATH` permanecem iguais por par.
- Payloads JSON semanticamente malformados, incluindo fase não textual, não
  causam traceback. Identidade de driver/compiler/toolchain/flags deve permanecer
  constante entre todos os runs do mesmo perfil.
- R-code, quatro sidecars, source snapshots e paths são rechecados após
  `resolve()`. Symlink/path escape falha fechado. `segment_evidence` é
  recalculado dos bytes retidos e comparado ao relatório e ao registro dentro de
  `artifacts`.
- Adulterações cobertas: slot, segmento, segmento duplicado, identidade, drift
  cross-run, path, sidecar, root ausente e JSON malformado.
- Revalidação real derivation: `status=pass`, `errors=[]`, SHA
  `7fe0512d944bc46eec627294815b9c432e84a52a3967aaaa713fd904763fffb9`.
- Revalidação real holdout: `status=pass`, `errors=[]`, SHA
  `323575c8c02cdaff3959b75aab53df0b58acc49e2efcc83794d3605cf2eb9d69`.
- Suíte completa: `221/221`; `python -m compileall -q src` passou.
- Graphify code-only: `1002` nodes, `2540` edges, `41` communities; quatro
  arquivos JSON/manifest/launch continuam sem nodes e serão reprocessados.
- Decisão: integridade de evidência endurecida; opcode, limites, operandos e
  corpo de procedure continuam desconhecidos. Decoder/IR permanecem bloqueados.
- Commit/PR: nenhum; alterações locais permanecem não commitadas.

### 2026-11-04 — stage/0-assign-path-analysis — reanálise offline

- Implementado `analyze_retained_assign_instruction_path_matrix`: reabre o
  relatório e os bytes retidos, revalida o contrato, recalcula evidência de
  segmentos, volatilidade, diffs, deltas estáveis e comparação entre modos, sem
  recompilar ou executar R-code.
- CLI: `--analyze-assign-instruction-path-matrix` com
  `--retained-artifacts-root`; JSON inválido, slots adulterados ou artefatos
  inválidos retornam `status=inconclusive`, sem resultado analítico parcial.
- Evidência preservada em `C:\Users\DANIEL~1\Documents\progress-r-evidence`;
  relatórios, source snapshots, sidecars e `raw-artifacts` copiados sem alterar
  os originais.
- Derivation analysis v2:
  `C:\Users\DANIEL~1\Documents\progress-r-evidence\assign-instruction-path-20261104-derivation-analysis-v2.json`;
  SHA-256 `67DA5492FE0A68503E2963AE7D205862BB3F6578E44FA9F31918544D18C34010`.
- Holdout analysis v2:
  `C:\Users\DANIEL~1\Documents\progress-r-evidence\assign-instruction-path-20261104-holdout-analysis-v2.json`;
  SHA-256 `CEC71DD96723D966977E14696425EA37F6159687AEAC924EB3B6237B50D2FC1C`.
- Validações duráveis: derivation
  `C:\Users\DANIEL~1\Documents\progress-r-evidence\assign-instruction-path-20261104-derivation-validation-v2.json`,
  SHA-256 `2B852713B12E6E047FABBE4A7F5E0313976460DFAAC4692717B1564193B227CF`;
  holdout
  `C:\Users\DANIEL~1\Documents\progress-r-evidence\assign-instruction-path-20261104-holdout-validation-v2.json`,
  SHA-256 `1AEA5391A7A8C045E39A5EF4508A0AD11B7ACA3F8AA58A1965E5C727FCBAA371`.
- Ambos os relatórios: `status=complete`, `complete=true`, validação `pass`,
  `errors=[]`, `160/160` observações carregadas e `finding_status=inconclusive`.
- As comparações `procedure_alpha_beta`, `order_ab_ba`, `operand_ab_swap` e
  `target_ab_target_swap` ficaram `candidate_status=partial` e
  `range_status=partial` entre `normal` e `min-size`; nenhum candidato sobreviveu
  integralmente aos dois modos.
- O relatório agora expõe contagens `common`, `normal_only` e `min_size_only`
  para candidatos e ranges; `partial` significa interseção não vazia, não
  equivalência completa.
- O hardening final compara o conjunto exato de `comparison_id` por modo,
  rejeita duplicatas e verifica `left_case`, `right_case`, `axis`, `role`,
  `status`, controles, segmentos, diff, delta e hashes armazenados; qualquer
  erro impede `finding_status` positivo.
- Cada assinatura agora preserva `signature_occurrences` com perfil, comparação,
  lado, slot, SHA-256 do R-code, caminho, offset, segmento e âncora. Análises v3:
  derivation `C:\Users\daniel_trajano\Documents\progress-r-evidence\assign-instruction-path-20261104-derivation-analysis-v3.json`,
  SHA-256 `F03C1DAD2752A67AC393904940D7E19FA6A4820B166F7C22977C978E73CA6A93`;
  holdout `C:\Users\daniel_trajano\Documents\progress-r-evidence\assign-instruction-path-20261104-holdout-analysis-v3.json`,
  SHA-256 `65A04F56C719A50C3C55F6AFF362A86BEC3ABD93AE20AD2CAA7D4A0BCA34FB9C`.
- Validações v3: derivation
  `C:\Users\daniel_trajano\Documents\progress-r-evidence\assign-instruction-path-20261104-derivation-validation-v3.json`,
  SHA-256 `2B852713B12E6E047FABBE4A7F5E0313976460DFAAC4692717B1564193B227CF`;
  holdout
  `C:\Users\daniel_trajano\Documents\progress-r-evidence\assign-instruction-path-20261104-holdout-validation-v3.json`,
  SHA-256 `1AEA5391A7A8C045E39A5EF4508A0AD11B7ACA3F8AA58A1965E5C727FCBAA371`.
- Determinismo confirmado: análises completas derivation e holdout produziram
  SHA idêntico sob `PYTHONHASHSEED=1` e `PYTHONHASHSEED=2`.
- Análises v4, com ordenação determinística e contenção integral de intervalo em
  segmento: derivation
  `C:\Users\daniel_trajano\Documents\progress-r-evidence\assign-instruction-path-20261104-derivation-analysis-v4.json`,
  SHA-256 `EC256DAF7070093DE9CD1F9E0B34E37E57B4AD1D531D4B01DF51FC2DF9A3B354`;
  holdout
  `C:\Users\daniel_trajano\Documents\progress-r-evidence\assign-instruction-path-20261104-holdout-analysis-v4.json`,
  SHA-256 `74309F61B616570CF785AF6F340EDC320602EA540226EFF1E70CE2EC6C6C124D`.
- Validações v4: derivation
  `C:\Users\daniel_trajano\Documents\progress-r-evidence\assign-instruction-path-20261104-derivation-validation-v4.json`,
  SHA-256 `2B852713B12E6E047FABBE4A7F5E0313976460DFAAC4692717B1564193B227CF`;
  holdout
  `C:\Users\daniel_trajano\Documents\progress-r-evidence\assign-instruction-path-20261104-holdout-validation-v4.json`,
  SHA-256 `1AEA5391A7A8C045E39A5EF4508A0AD11B7ACA3F8AA58A1965E5C727FCBAA371`.
- Derivation teve candidatos comuns `5/2/2/2` nas comparações procedure/order/
  operand/target, um candidato apenas em `normal` por comparação e zero apenas
  em `min-size`. Holdout repetiu os counts de candidatos; ranges permaneceram
  parciais.
- Testes diretos cobrem `slot_id`, shape de modo, delta, identidade de comparação,
  comparação extra/duplicada/ausente, bounds, ambiguidade, ocorrência retida e
  determinismo entre hash seeds; adulterações retornam `status=inconclusive` e
  `complete=false`; suíte final `224/224`.
- Decisão: reanálise reproduzível está fechada, mas o finding continua
  inconclusivo. Opcode, limites, operandos, corpo de procedure e decoder/IR
  permanecem bloqueados.
- Commit/PR: nenhum; alterações locais permanecem não commitadas.

### 2026-11-04 — stage/0-assign-occurrence-proof — prova direta de ocorrências

- O analyzer agora rejeita cada `comparison_id` ausente, vazio, nulo ou não-string
  em `mode_reports`, preservando `status=inconclusive` e
  `stored-mode-comparison-id-invalid` sem traceback.
- Cada `signature_occurrence` agora contém `verification` com estados separados
  para SHA-256 do artefato retido, bytes do span alterado, contenção do intervalo
  no segmento e bytes das âncoras antes/depois. `segment.status=observed` só entra
  como verificado após a checagem direta do restante da ocorrência.
- A checagem usa os bytes retidos, não apenas `removed_hex`/`added_hex` ou
  previews. Span com tamanho incompatível retorna `preview-only`; mismatch de
  bytes ou SHA retorna `mismatch`; âncora ausente permanece `partial`.
- Derivation analysis v5:
  `C:\Users\daniel_trajano\Documents\progress-r-evidence\assign-instruction-path-20261104-derivation-analysis-v5.json`;
  SHA-256 `5C2D5409B33A0F7B881BA44D2FFC4C084667B92ACA224A75238F508345B4FF82`.
- Holdout analysis v5:
  `C:\Users\daniel_trajano\Documents\progress-r-evidence\assign-instruction-path-20261104-holdout-analysis-v5.json`;
  SHA-256 `BC88C8B751F001DDBA86AC59230CCD2CA70CF247A323B94E8E077D6331064191`.
- Validações v5 retornaram `status=pass`, `errors=[]`: derivation
  `C:\Users\daniel_trajano\Documents\progress-r-evidence\assign-instruction-path-20261104-derivation-validation-v5.json`,
  SHA-256 `2B852713B12E6E047FABBE4A7F5E0313976460DFAAC4692717B1564193B227CF`;
  holdout
  `C:\Users\daniel_trajano\Documents\progress-r-evidence\assign-instruction-path-20261104-holdout-validation-v5.json`,
  SHA-256 `1AEA5391A7A8C045E39A5EF4508A0AD11B7ACA3F8AA58A1965E5C727FCBAA371`.
- Ambas as análises permanecem `status=complete`, `complete=true`, `160/160`
  observações carregadas e `finding_status=inconclusive`; a prova de ocorrência
  não promove bytes a opcode, limite de instrução, operando ou corpo de procedure.
- Análises v5 produziram SHA idêntico sob `PYTHONHASHSEED=1` e `2`.
- Suíte completa: `224/224`; `python -m compileall -q src tests` e
  `git diff --check` passaram.

### 2026-11-04 — stage/1-text-recovery

- [x] Extrair candidatos ASCII, CP850, UTF-8, UTF-16LE e UTF-16BE com offsets,
      intervalos, confiança e `raw_hex`.
- [x] Não limitar strings por padrão na inspeção de um arquivo admitido.
- [x] Gerar `.p` CP850 documental com marcadores de procedure e textos observados.
- [x] Marcar saída como `partial-non-compilable`; corpos e lógica permanecem
      desconhecidos.
- [x] Integrar saída no serviço, CLI, relatório JSON, aba Código `.p` e logs GUI.
- [x] Planejar JSON e `.p` como par; política CLI `fail`/`suffix` não sobrescreve
      artefatos existentes.
- [ ] Provar cobertura de todos os segmentos textuais de um perfil OpenEdge 12.2.
- [ ] Recuperar comandos/expressões/fluxo com decoder de opcode validado.

### 2026-11-09 — dev — plano decidido

Ordem: 0 higiene → 1 fechar Fase 1 → 2 stride de opcode; 3 estática em paralelo.

- Etapa 0: sincronizar o documento de progresso; branch `stage/0-assign-path-admission`
  não existe mais, local nem remota (confirmado por `git ls-remote`).
- Etapa 1 (`stage/1-mvp-desktop-closeout`): instalador regenerado, Windows Sandbox
  aprovado, mapa RF. Gate para promover `dev` a `main`.
- Etapa 2 (`stage/2-opcode-stride`): N cópias (1..8) de statement idêntico em
  procedure fixa, perfis normal e MIN-SIZE, path/`PROPATH` controlados; medir
  largura `k` por regressão de `directory:43`, diff N vs N+1, séries de campo
  (alvo e literal); congelar `k`, layout e hash; holdout N=11 e variável nova.
  Time-box: 2 rodadas. Sem `k` estável e holdout `pass`, registrar bloqueio e
  manter o produto como inspetor (foco Fase 4).
- Etapa 3: Ghidra headless local só sobre `0x00a130f0`, estático, sem executar
  o alvo, timeout maior. Depuração dinâmica não autorizada.
- Etapa 4 (reconstrução mínima) só se a etapa 2 passar.
- `tests.test_segments`: 37 testes aprovados, incluindo limites, truncamento,
  EOF, proveniência, rejeições do scanner legado e ambiguidade de candidatos.
- compileall e git diff --check aprovados.
- F5 equivalente com QT_QPA_PLATFORM=offscreen aprovado.
- Testes reexecutados nesta sessão após a alteração do parser, incluindo a
  desambiguação de IDs normais repetidos e diagnósticos de overlap.
- `graphify-out/GRAPH_REPORT.md` é navegação auxiliar; `referencias/` continua
  fora do grafo por regra de ignore.

### 2026-11-09 — stage/1-mvp-desktop-closeout — Fase 1

- [x] `--self-test INPUT.r OUTPUT_DIR` headless no `.exe`: inspeciona, valida JSON
      e `.p` CP850, nunca sobrescreve, grava `self-test.json` (exit 0/2/64).
- [x] Release regenerado: instalador 47.428.547 bytes, SHA-256
      `8b3e7dc62b18d0b7517a71930b628069899a49f77c52577fdbad36e386dd0b11`.
- [x] Homologação em Windows Sandbox limpo (Windows 11 Enterprise 26100, sem
      Python, rede desligada): instalar, `--self-test`, abrir GUI, desinstalar,
      diretório removido; validador exit 0. Evidência durável em
      `Documents\progress-r-evidence\phase1-homologation-20261109\`;
      `homologation.json` SHA-256
      `7401f57b611c203d6981b635f79dc2cf407b046eea8c1ae12e6d45b3c5232ff9`.
- [x] Matriz RF-01..08 e RF-16 com testes nomeados em
      `docs/phase-1-verification.md`; 8 testes de aceite novos.
- Lacunas registradas: `.p` com LF (CRLF configurável do PRD não implementado);
  uma imagem de Windows (sem Windows 10, sem CI); executável não assinado;
  cancelamento dentro de uma etapa; teste que lança `powershell` deixava a suíte
  intermitente (8/13 com, 0/22 sem; mecanismo não identificado) e virou opt-in.
- Decoder, IR, opcode e `.p` funcional continuam bloqueados; produto segue
  `inspector/partial reconstructor`.

### 2026-11-09 — stage/2-opcode-stride — experimento de stride

Pergunta: como os bytes do R-code crescem com N statements `ASSIGN` idênticos e onde
fica o literal de cada um. Perfil estudado: OpenEdge 12.2, normal e `MIN-SIZE`.

- [x] Matriz: 56 casos na derivação (N até 14), 12 no holdout (N = 16, 17 e
      literais inéditos); um só caminho de compilação e `PROPATH`; 112/112 e
      24/24 compilações aceitas por perfil. Nenhum R-code executado.
- [x] Derivação (ambos os perfis): os literais formam uma pilha **contígua de
      frames de 32 bytes** em coordenadas de arquivo, literal como int32 little-
      endian em `A - 32*t` (`A`: `directory:1`+79 normal, `directory:43`+255
      `MIN-SIZE`); bytes invariantes `04 04` nos offsets 9–10 da janela; modelos
      exatos de crescimento por segmento; contadores `N+18`.
- [x] Regra congelada antes do holdout: normal
      `03dec0d17e12edcca87e19d4491ea7b32d9055f13f1e7e8229d6f9eb398b8932`,
      `MIN-SIZE` `35225d4c9cd74d8af72caff89f63340b4869c1705f9e8f54817219319dc5bd12`.
- Holdout rodada 1: tamanhos 36/36 e 30/30, pilha de literais 4/4, template 4/4,
  contadores 8/8 e 2/2; **gate de campo 0/2 nos dois perfis** (comparava o arquivo
  inteiro com baseline de outra sessão; cabeçalho tem timestamp, par checksum-like
  e 32 bytes de alta entropia). Resultado oficial: `fail`.
- Holdout rodada 2 (única mudança declarada: campo só em ranges verificados, com
  âncora da mesma sessão e literais novos; regra intacta): `MIN-SIZE` pass 3/3,
  normal 2/3 (`2000000011` muda `directory:1` 210 e 530, 4º byte de campos
  voláteis que as duas repetições não marcaram por acaso).
- Diagnóstico pós-hoc (não é gate): com máscara de voláteis unida da derivação,
  a rodada 2 passaria 3/3 nos dois perfis.
- Holdout rodada 3 (extensão do time-box, com o aval do usuário; regra intacta;
  contagens 18/19 e literais `777777777`, `1000`, `65535` inéditos; gate de campo
  com a máscara de voláteis da derivação, recusada se cobrir um slot de literal):
  **pass nos dois perfis** (55/55 normal, 43/43 `MIN-SIZE`). A máscara não foi
  necessária: os 3 itens de campo também passam com o gate da rodada 2. O validador
  foi ajustado após ver a rodada 2 falhar, então não é um pass pré-registrado.
- Evidência em `Documents\progress-r-evidence\stride-*` (hashes em
  `docs/opcode-proof-investigation.md`).

### 2026-11-09 — stage/2-target-ids — B: alvo (variável) de cada statement

- [x] Reanálise sem compilar: o "N-1 e N-2 sumidos" era artefato. O statement 1 não
      difere entre `spread` e `sequence`, e os demais registros ficam **fora dos
      ranges verificados** (a pilha atravessa o fim de `directory:1` e a lacuna
      antes de `fixed:init`). Os campos de ponteiro voláteis não têm relação com os ids.
- [x] Descoberto por busca (só casos `spread`): registros contíguos com passo 112 em
      coordenadas de arquivo, id em `+0` e `+14`, âncora do mais novo em `fixed:init`+60
      (normal) e fim de `directory:1`+99 (`MIN-SIZE`), id = nº de declaração + 1.
      526 bytes verificados por perfil nos 41 casos de derivação, 0 inconsistentes.
- [x] Regra congelada antes do holdout: normal
      `852df461ac8bb166baea325fb11c02e3f56b136f2483e42a380a1cbc02ce2d17`,
      `MIN-SIZE` `28ac27584bcddb04a7764b518136f7b73e9ae35d69363c3fc6ef277e0962be34`.
- [x] Holdout `holdout-target` (permutações, repetições, só `sampleVal12`, N até 12;
      nenhuma ordem identidade): **pass na 1ª rodada** nos dois perfis, 14/14 itens,
      116 bytes cada, 0 divergências. Controles negativos reais reprovam (constante,
      passo, âncora e offset alterados).
- Limites: só `ASSIGN sampleValNN = literal.`, OpenEdge 12.2, id de 1 byte. Não
  cobre `a = a + 1`, outros tipos/statements, tabelas, escopos nem fluxo. Ainda não é
  decoder: não há fronteira de instrução/opcode nem `.p` gerado.
- Não provado: `a = a + 1`, outros comandos, fluxo, outras versões. O decoder desta
  família foi construído em `stage/4-min-reconstruction` (entrada seguinte).

### 2026-11-09 — stage/4-min-reconstruction — D: reconstrução mínima

- [x] `assign_decoder.py` (só bytes; recusa com motivo; proveniência por statement),
      `assign_generator.py` (só a IR; teste AST proíbe acesso a arquivos),
      `assign_rules.py` (regras congeladas embutidas, conferidas contra a evidência),
      `recon.py` (harness: recompila e compara) e CLI `--freeze-reconstruction-plan`,
      `--run-openedge-reconstruction`, `--reconstruct-assign-literals`.
- [x] Do `.r` sai: N (tamanhos de 4 ranges e contadores concordam), literais, variável de
      cada statement, 12 nomes de variável, 2 procedures com a caixa original. Domínio:
      N 2..19 (normal) e 1..19 (`MIN-SIZE`), literais 0..2147483647.
- [x] Smoke antes do congelamento achou duas diferenças reais: os "contadores" são números
      de linha (o original tem 1 linha de comentário) e `MIN-SIZE` guarda a caixa dos
      nomes de procedure em tokens NUL-delimitados.
- [x] Rodada 1 (plano `dbac0727…`): `MIN-SIZE` pass 16/16; **normal fail 1/16**: arquivo
      truncado em 1 byte de padding ainda decodificava. Falha registrada.
- [x] Rodada 2 (mudança declarada: checagem da cauda do arquivo; fontes todas novas;
      plano `db35223a…`): **pass 16/16 nos dois perfis**. 8 casos de gate idênticos nos
      ranges verificados (1268..4727 bytes comparados cada), 6 controles recusados
      (`a = a + 1`, literal negativo, N=20 e 24, cópia de variável, `IF`), 445 `.r` do
      corpus recusados, truncamentos recusados e 400 flips sem exceção. Exploratório:
      nomes fora de ordem alfabética também recompilam idênticos (id = ordem de declaração).
      Como o ajuste seguiu uma falha, o pass é mais fraco que um pass de 1ª rodada.
- Ponta a ponta: `--reconstruct-assign-literals` num `.r` do holdout gera um `.p` igual à
  fonte original, exceto o comentário da linha 1 (conteúdo não recuperável).
- Limites: só a família (12 `INTEGER NO-UNDO`, 1ª procedure só `RETURN.`, última com todos
  os `ASSIGN`), OpenEdge 12.2, um comprimento de caminho de compilação. Sem fluxo,
  expressões, outros tipos, tabelas, parâmetros. Classe do resultado: `family-validated`.
- Evidência em `Documents\progress-r-evidence\recon-*` (hashes em
  `docs/opcode-proof-investigation.md`).

### 2026-11-09 — stage/6-output-fidelity — Etapa 6: fidelidade de saída (T03–T07, T06b)

- T03: fim de linha do `.p` configurável (`AppConfig.line_ending`, domínio
  `crlf`/`lf`, default `crlf` conforme PRD §"Regras de exportação"); `reconstruction.py`
  não fixa mais LF. Evidência: teste lê os bytes gravados e exige `\r\n` sem `\n`
  solitário (`tests/test_reconstruction.py`); suíte `Ran 369 tests` / `OK (skipped=1)`.
  Config gravada sem a chave cai no diagnóstico `invalid configuration; defaults used`,
  não em crash.
- T04: `line_ending` da `AppConfig` chega a todas as saídas `.p` do produto —
  CLI (`cli.py:949,959`), serviço (`inspection_service.py:142,162,246`), relatório
  (`report.py:87`), self-test (`selftest.py:83` via `app.py:17`) e GUI
  (`gui/main_window.py:229` → `gui/workers.py:49`). Evidência: testes que leem os BYTES
  do `.p` por caminho (`tests/test_inspection_service.py:50-85`,
  `tests/test_selftest.py:134-176`, `tests/test_reconstruction.py:104-159`); suíte
  `Ran 377 tests` / `OK (skipped=1)`, `compileall` e `git diff --check` com exit 0.
  Limites: sem flag CLI `--line-ending` (valor vem só de settings, como `conflict_policy`);
  sem controle novo na GUI; saída segue CP850, sem reconversão.
- T05: o relatório JSON declara como o `.p` irmão foi gravado —
  `reconstruction.output_encoding = "cp850"` (de `config.DEFAULT_OUTPUT_ENCODING`) e
  `reconstruction.line_ending` com o valor normalizado em minúsculas
  (`reconstruction.py:163-165`); `source_encoding` foi mantido, não renomeado. Evidência:
  testes que gravam `.p` + relatório e comparam os bytes nos dois casos
  (`tests/test_reconstruction.py:188-262`, `tests/test_inspection_service.py:63-78`);
  suíte `Ran 382 tests` / `OK (skipped=1)`, `compileall` e `git diff --check` com exit 0.
  Limites: não prova compilação OpenEdge; `result_class` inalterada; modo recursivo
  ainda achata a subárvore de entrada (T06).
- T06: no modo recursivo a saída espelha a subárvore de entrada. A varredura
  guarda a raiz de cada `.r` (`models.py:37` `InputCollection.roots`,
  `models.py:60` `InspectionRequest.input_root`) e o serviço grava em
  `output_directory/<relativo>` (`inspection_service.py:154-167`, propagação em `:257-269`).
  `.r` fora da raiz ou passado avulso mantém a saída achatada (`ValueError` →
  caminho plano, `:159-164`); `assert_safe_output_directory` roda no diretório efetivo
  (`:165-166`), então saída dentro de `referencias/` continua falhando. Evidência:
  `tests/test_inspection_service.py:189-258` (espelho de 2 níveis com basenames repetidos,
  layout plano para arquivo avulso, `conflict_policy` `fail`/`suffix` dentro da subpasta,
  bloqueio do corpus); suíte `Ran 386 tests` / `OK (skipped=1)`, `compileall` e
  `git diff --check` com exit 0. Limites: o fluxo "Adicionar pasta" da GUI
  (`gui/main_window.py` `_add_candidates`) achata para arquivos antes de enfileirar, então
  o espelhamento não foi provado end-to-end pela tela; nenhuma flag nova de CLI/config.
- T07: o relatório JSON declara `reconstruction.source_hint` com domínio fechado
  (`unknown` default, `w-referenced`) e `source_hint_evidence` com offset, valor, regra
  (`text_evidence_w_extension_token_v1`) e confiança `inferred`
  (`reconstruction.py:56-83,190-197`). O acerto vem só de `TextEvidence` extraída do próprio
  `.r`; o nome do arquivo em disco nunca decide. Em `w-referenced` o `.p` ganha aviso no bloco
  WARNINGS dizendo que é referência a `.w`, não prova de origem, e que artefatos visuais não
  são recuperados. Evidência: `tests/test_reconstruction.py:230-275` (acerto com offset real,
  ausência, e `algo.w.r` continuando `unknown`); suíte `Ran 389 tests` / `OK (skipped=1)`,
  `compileall` e `git diff --check` com exit 0. Limites: `result_class` inalterada; detecção
  por regex sobre texto já extraído, sem varredura independente dos bytes; offset de spans
  utf-16 usa bytes-por-char uniforme do span; nenhuma estrutura de UI é detectada.
- T06b: o espelhamento da subárvore passou a valer também pela GUI. A raiz
  escolhida em "Adicionar pasta" é retida por item da fila (`gui/input_model.py:22,80-94,121-123`
  `InputRow.root`/`InputRowModel.roots`), repassada pelo worker (`gui/workers.py:29,38,52`) e
  aceita por `InspectionService.inspect_paths(roots=...)` (`inspection_service.py:244-283`,
  kwarg opcional; assinaturas e CLI inalteradas). Evidência: `tests/test_workers.py:45-99`
  (2 níveis com basename `x.r` repetido saindo em `out/a/x.p` e `out/b/sub/x.p`; arquivo
  avulso com `roots=(None,)` seguindo plano); suíte `Ran 394 tests` / `OK (skipped=1)`,
  `compileall` e `git diff --check` com exit 0. Limites: não exercitado em GUI real
  (apenas Qt offscreen); fecha o limite declarado na T06.

### 2026-11-10 — stage/8-openedge-validation — T13

- Correção coberta por 3 testes; suíte `Ran 423 tests` / `OK (skipped=1)`;
  `python -m compileall -q src tests packaging` e `git diff --check` com exit 0.
- Limites: GUI ainda não fornece config ao fluxo; `result_class` do topo permanece
  `metadata`; nenhum OpenEdge real foi executado.
### 2026-11-10 — Etapa 10: compilação real, gate conforme plano

O plano congelado prevê o gate normal `gate-n1-single` como `unknown` e
`identical` para `min-size`. O caminho normal da CLI compilou os `.p` reconstruídos
de 15 dos 16 gates dos perfis normal e min-size com OpenEdge 12.2 e os promoveu a
`compilation-validated`. A recusa esperada de `gate-n1-single` reportou
`segment sizes and counters do not agree on one statement count`. Os 12 controles
e `referencias/matador.r` foram recusados e não promovidos. A compilação dos
respectivos arquivos documentais não comprova reconstrução funcional. A repetição
do gate normal `gate-n2-zero-one` produziu o mesmo SHA-256 de `.p`:
`1155992433f630c6e5322c42e7576d2df00c1765c06383d92d5b6c37b4bd27fd`.

Comando: `python -m progress_decompiler.cli --r-code <r> --output <relatorio>
--source-output <p> --openedge-executable C:\Progress\DLC122\bin\_progres.exe
--openedge-dlc C:\Progress\DLC122 --openedge-wrkdir <wrk>`. Arquivos, relatórios,
comandos e hashes SHA-256 por caso estão fora do repositório em
`%USERPROFILE%\Documents\progress-r-evidence\product-compile-20261110\summary-v2.json`.
O `ALL PASS` do primeiro script era inválido: ignorava a falha de uma asserção
baseada na expectativa equivocada. O resumo v2 compara cada caso com o plano:
30 registros, incluindo repetição e corpus, 30 passam.
SHA-256 do compilador: `96c98a49120c7b9c943f754f88f5e60353f088c5a9d977147d58bd5c324e7277`.
O driver executa COMPILE da cópia do `.p`, sem RUN do alvo. O teste opt-in do
serviço de inspeção com `PROGRESS_R_OPENEDGE_DLC=C:\Progress\DLC122` passou
na execução de 25 testes (`OK`).

Após corrigir o texto neutro no cabeçalho `.p` e no campo `claim`, a CLI foi
reexecutada nos dois perfis e em um controle. Hashes SHA-256 de `.p` e relatório:

| Perfil/caso | `.p` | relatório | Resultado |
|---|---|---|---|
| normal/gate-n2-zero-one | `98965d38a7d6bb82f6dcc455e28caa3ae7f1758a5461690b22773147ad516424` | `221e2a22ce619efea8b7607690dd54bc0f52b5d73bfdc3a1bb58248afbcb82b4` | compilation-validated, compiled, 0 |
| min-size/gate-n2-zero-one | `a3f7dd0bf84de5d74d316e1edf3465125759fffd404d3fa8fd489bff87a74761` | `cf343060169121845d8ba46a5f3e6acfc092cb69fe592e01db7400b52a40a692` | compilation-validated, compiled, 0 |
| normal/control-negative-n3 | `1c44ef61725d22ae69326007153a330ec61b03fe876b1950efcfa26959498b5a` | `7a20ae82762a28f52e17cc29db11118fd1ab39f2f37b561a92bb42976e6c00c6` | recusado, partial-non-compilable, compiled, 0 |

Os `.r` de entrada, seus hashes e a execução estão em `recheck-v2.json` e
`recheck-v2.py`, no diretório externo acima. O `.p` não é reescrito após compilar.
Suíte final sem opt-in: `Ran 428 tests in 154.410s`, `OK (skipped=2)`;
teste opt-in isolado com DLC: `Ran 1 test in 0.289s`, `OK`. `compileall` e
`git diff --check`: exit 0.

Resultado: gate da Etapa 10 passa conforme o plano congelado. Limites: a classe
validada só se aplica à família `ASSIGN var = literal.` nos artefatos do experimento
controlado com OpenEdge 12.2. O gate do PRD para descompilação funcional não foi
atingido: não há corpus independente nem comportamento validado.

## 2026-11-11 — stage/16-function-decoder — Etapas 13–16: decoder de FUNCTION e gate do PRD no subconjunto

O decoder `function-decoder-v2` porta a regra de pesquisa para o produto, com
checagens de limites, e o relatório registra resultados, recusas e offsets.
A reconstrução emite funções decodificadas a partir apenas do `.r`, em `.p`
CP850, mantendo o restante documental. As fontes pareadas servem exclusivamente
como oráculos de validação. Commits: `69f97e5`, `8ded8db` e `a44a235`.

Evidências externas, sob `%USERPROFILE%\Documents\progress-r-evidence` (SHA-256):

| Artefato | SHA-256 |
|---|---|
| `expr-15/spec-v1.json` | `775af4a17719227965a4e4f4832390e92f870e63b1d6a851584fb136f4d7b6ec` |
| `expr-15/index.json` | `ea5473008018b637113e67604cbdb18e34d2cfaf31352eb2d7bddc5fbbe7a2b6` |
| `expr-15/decode-rule-v1.py` | `7d4602e2742e9fa5e4f63e4a06da5b42ba87c97273f9b16bb2b10e1baf1aaf9b` |
| `holdout-16/index.json` | `eee93bcba4dc89a55332813778b7b031a73ae78e4836bed6ee2e731e14412ca5` |
| `expr-15/decode-rule-v2.py` | `43abf5db801de30da7553a8bb42ea10f0f7d49b73af28d2cce968081572027f9` |
| `holdout-17/index.json` | `7ea849a442eb6583d985a01f9c9c565a7b94c084040169fe7f6b2b4c6fb3d452` |
| `gate-20261111/gate-summary.json` | `8c4b90cbea8fa500cce94849c0a937b5c705773d5c0a2aa2e19139ea0b996679` |
| `gate-product-20261111/gate-summary.json` | `eaa83c23ca0e8354c7c986d4be7deee8da80f64d000bb7961983bdd73dff7d24` |

A v1 foi **reprovada** no holdout-16 por falsas aceitações de `IF … THEN DO:`
e `MESSAGE`; o índice também inclui compilações sem `.r`, não resultados de
sucesso uniformes. A v2 foi congelada antes do holdout-17. Na avaliação dos 11
casos: quatro saídas idênticas, duas consideradas equivalentes apesar de nomes
de locais sintetizados/ordem, cinco recusas corretas e zero falsas aceitações.
**O critério de equivalência não foi escrito antes do holdout**; as duas
equivalências são avaliação posterior, não um critério pré-registrado.

O gate de pesquisa registrou quatro compilações e 40/40 chamadas SAME. O gate
do produto registrou quatro arquivos com funções decodificadas, seis funções
decodificadas, 15 recusadas, quatro compilações bem-sucedidas, 94 SAME e zero
DIFF. Os quatro pares de corpus independente foram `dvbb01`, `dvcs05b`,
`dvcs05c` e `dvpd01t`. Os vetores são limitados a 64 chamadas por função e o
harness compara resultados convertidos a texto: isso não prova equivalência
geral. Executaram-se apenas drivers de compilação e harnesses gerados em batch,
sem executar os `.r` de entrada; o harness contém corpos dos oráculos e não é
uma sandbox de segurança. Os oráculos usados foram inspecionados para a execução.

O gate do PRD para **descompilação funcional** foi atingido somente para o
subconjunto testado de FUNCTION em OpenEdge 12.2 normal: RETURN, IF [ELSE],
ASSIGN e expressões com `+ - * /`, comparações, AND/OR/NOT, TRIM, SUBSTRING e
constantes INTEGER/CHARACTER/LOGICAL/`?`, conforme as restrições do decoder.
Limites de instrução, decoder, representação intermediária mínima e geração `.p`
são evidenciados nesse escopo, não em todas as combinações possíveis. A
compilação dos `.p` parciais e as comparações dos vetores não comprovam o
comportamento do programa inteiro. Procedures, bloco principal, DB/FOR EACH,
DO/CASE/laços, DECIMAL, MIN-SIZE e as 15 funções recusadas permanecem fora do
escopo comprovado. O produto continua um **reconstrutor parcial**, não um
descompilador geral.

## 2026-11-11 — stage/17-decoder-v3 — Etapa 17: decoder v3

Decoder v3 e regra congelada cobrem, nos limites testados, DATE/DECIMAL,
CAPS/UPPER/LC, LENGTH/INDEX/INTEGER/STRING/REPLACE, chamadas entre funções e
ASSIGN múltiplo. Corrige a ordem invertida dos filhos de `REPLACE` e a
renderização de tipo desconhecido como `?` na v2, agora recusado. Commits:
`743aa22`, `dde4830` e o commit desta entrada, identificável por sua mensagem
`docs(progress): record decoder v3` no histórico Git.

Evidências externas sob `%USERPROFILE%\Documents\progress-r-evidence` (SHA-256):

| Artefato | Resultado | SHA-256 |
|---|---|---|
| `expr-17/index.json` | 90/90 | `55861ceca674a8b22b8d9e3d1bff13704cb8fb03b92bce11051dfe241a3d5aef` |
| `expr-17b/index.json` | 42/42 | `7bb50c8c5d1aa9521cb7bca20744172c830555774a5a1c607764f6ffafb18844` |
| regra decoder v3 | congelada | `5a30919a8633759e36db090b6321e70a366daa6180ff32f7cd693d7ec2710417` |
| `holdout-18/index.json` | 39/39 | `235f54976a7eb4a1cbf29905c4cb29189b042c53a18026c37acc006eaea3b35f` |
| gate anterior do corpus v3 | 8 decodificadas/13 recusadas; 106 SAME | `1300c8aba0c860a38d1431324b0fcd4096b16a74863ce2bef8454096cf9f3017` |
| `v3c` corpus | 106 SAME; 0 `messages_equal`, 0 SAME-ERROR/DIFF | `37ba82e305ec7aa22d983df47404bd6732526aaff4ef503a005eab67da9623ec` |
| holdout v3c | 210 SAME, 12 mensagens iguais; 0 SAME-ERROR/DIFF | `ddd70f5da083dd0d33f0c89dd87bda3b9922340dc53b41764eada89454cf6367` |

Os arquivos v3c foram gerados antes do endurecimento posterior que exige número
em `ERR:` e marca timeout como `run-failed`. Os 316 resultados gravados foram
reclassificados com o código final, sem divergência; os gates não foram
reexecutados após esses ajustes.

No holdout-18: quatro resultados idênticos, três equivalentes em nomes/ordem
(CAPS≡UPPER), seis recusas corretas e zero falsas aceitações. O critério de
equivalência da Etapa 16 não foi pré-registrado; equivalência posterior não é
critério anterior. Holdout v3c teve sete compilações e verificou assertivamente
pelo menos um SAME sem mensagem por função. Mensagens de overflow INTEGER nos
casos com INTEGER e DATE e de REPLACE com padrão vazio ocorreram igualmente
no oráculo; esse comportamento
observado não é garantia geral da linguagem.

A comparação cobre somente vetores limitados e valores convertidos por
`STRING`; resultados contendo delimitadores ou quebras de linha podem tornar
o protocolo inconclusivo. Normalizar localização nas mensagens não demonstra
equivalência de efeitos externos nem comportamento do programa completo.

Cobertura restrita aos casos comportamentais medidos: DO/laços/LEAVE/CASE/
IF…DO/FORWARD/OUTPUT/ENTRY, STRING com formato, SUBSTRING 2, procedures, bloco
principal, DB e MIN-SIZE permanecem fora da reconstrução funcional comprovada.
Os resultados não autorizam generalização; produto permanece reconstrutor
parcial.

## 2026-11-11 — stage/18-control-flow — Etapa 18: decoder v5 (frames, variáveis, fluxo de controle)

A v3 podia traduzir slots de frames distintos incorretamente: `p+gv` virava
`p+p`; o campo interpretado como flag no par `ASSIGN` era o frame, e `INITIAL`
era perdido. A v5 corrige esses casos. As derivações
de expressões foram registradas em `expr-18` a `expr-18g`. A v4, regra
`A069795C…`, foi reprovada no holdout-19 por falhas em laços aninhados,
`LEAVE` rotulado e fim de bloco.

A v5 foi congelada antes do holdout-20/20b: SHA-256
`FDA7FE7E9865C250733309BEED38365288EB13EF5A2FF2875B52F735A17F6C63`. O
holdout-20/20b registrou 232 SAME, 0 DIFF, sete recusas corretas e zero falsas
aceitações. O corpus registrou 16/397 SAME, 0 DIFF. Hashes dos gates do produto:
`29210186066EDC022746A761BD45C9134A938F7A50C93C3E8DE8A2F43760498C` e
`EE674D7E4C6C9E45CB30B90643DA04ADF13BE6AAE7268A7CCD04CB92DB2DA894`. Commits:
`d2e7f46` e `d22df67`.

Resultados limitados aos casos medidos; não demonstram descompilação geral. O
produto permanece reconstrutor parcial.

## 2026-11-11 — stage/20-forward-builtins — Etapa 20: decoder v6 (FORWARD, ASSIGN inline, builtins)

No corpus, três casos com `FORWARD` foram recusados. A pesquisa identificou
opcode `0x48` como `ASC` e registro `0x8` como tabela de pares `ASSIGN` inline.
As derivações de expressões estão em `expr-20`, `expr-20b`, `expr-20c` e
`expr-20d`. O bloco sem nome de uma função `FORWARD` é associado pela primeira
linha da entrada única na tabela de linhas; índices de chamadas seguem a ordem
de declaração.

A v6 foi congelada antes do holdout-21: SHA-256
`D1A00A7D0D7710CB75A2D7F3F5E5433CE524D9E827E40E2833EBCC4996BF1514`. Foi
corrigido no harness o separador `|`, que produzia DIFF falso; `SAME` falso
nunca ocorreu. A pesquisa da correção tem SHA-256
`582319EBF19B6F231126E5121F508930D3E1BF51AAFB74984F026B9A026EDC4C` e a
correção também foi aplicada ao produto. A extração do oráculo `FORWARD` foi
corrigida. Hashes dos gates: `81E2BE7DFE109A50D200284B5ADD9C74D9494BB5F96EE0C14ABF54A8B53DF6F0`
e `49AF731CB64140962949BBF80FCF412AEBCE73917B13D68D800C12AB2A6769D1`.
Commits: `ccf8a7e` e `ad0ead0`.

Limites: evidência restrita às derivações e verificações citadas; três recusas
de corpus não estabelecem cobertura geral de `FORWARD`. Não implica semântica
geral de opcode/registros, nem descompilação geral; produto permanece
reconstrutor parcial.

## 2026-11-11 — stage/21-case-repeat — Etapa 21: decoder v7 (CASE, REPEAT, fim de bloco por linha END)

A falsa tradução publicada na release v0.1.0 era da v5 e também afetava a v6
em `dev`: `IF THEN DO` sem `ELSE` usava `BLK+20` incorretamente para encerrar
blocos com três ou mais comandos.
Em `dvcs05b`/`dvcs05c`, `fnNatExcluida` tinha `RETURN FALSE` fora de `DO` e
`piEspDocto=6` permanecia inalcançável. Vetores anteriores não incluíam `6`, e
o produto truncava vetores em 64.

A v7 usa a linha `END` como limite de frame (`+0x4C`), recusa o caso
inalcançável e confere linhas. Derivações: `expr-21`, `expr-21b`, `expr-21c` e
`expr-21d`. O harness de comparação, que usava `CHR(1)` como delimitador e
colidia com um valor `CHR(1)`, foi corrigido para comprimento prefixado.

A regra `53719BBCB1285F0D74F07E60674161EC9F0E590903764ED08255FB1EF25AEE76`
foi congelada antes do holdout-22: 309 SAME, 0 DIFF, 7 recusas, 0 falsas
aceitações; duas recusas conservadoras de `DO` em linha única. No corpus: 578
SAME, 0 DIFF. Hash do produto:
`7F9008B36CDBF9D5A0E5362D77102A54BB195DE64C232BCCD55F40EA90A871EC`.
Hash do holdout: `0586E06F75AF405296F5794D0DFC115371DA579FA3A4740AD9BD21628AFC6ECC`.
Commits: `1ae46ed` e `3008bcb`.

Resultados limitados aos vetores e casos medidos; recusas conservadoras e
corpus não demonstram cobertura geral. O produto permanece reconstrutor
parcial.

## 2026-11-12 — stage/22-release-0-1-1

O dono decidiu retirar a pré-release v0.1.0 por conter a falsa tradução descrita
na Etapa 21 e preparar v0.1.1 com decoder v7. Remoção da release anterior e
publicação da nova ficam com o planner. A Fase 1 continua aberta.

## 2026-11-12 — stage/23-procedures — Etapa 23: decoder v8 (procedures internas)

A análise dos registros identificou o nome da procedure em `A+k`, `f[1]=self+4`
e `f[5]` como trailer local. A base local `L` contém assinatura e handlers;
entradas de parâmetro em `+0x38` são cabeçalhos de frame. Cada procedure usa
frame próprio, protegendo referências globais. `RETURN.` foi identificado como
constante CHARACTER vazia. Esses achados sustentam apenas a família decodificada.

A regra v8, SHA-256
`FBECB1A4A74EE4DD8C9D41EFC36933D56BBBCA0AB99AC8AA36CBBB449A808ED7`, foi
congelada antes de holdout-23. Holdout: 14 casos; 8 unidades decodificadas (7
procedures e 1 função auxiliar), 121 SAME, 0 DIFF; `Pv` decodificada sem oráculo,
não validada; 10 procedures recusadas e 0 aceitações indevidas. Das recusas, 7
negativos esperados: referência global, `RUN`, forma sem `NO-UNDO`, sem parâmetro,
`EXTENT`, `MESSAGE` e `ON ERROR`. Três recusas conservadoras: loop como último
comando, `REPEAT` com `ASSIGN` inline no início e `SUBSTRING/2`. `Pv` (`PRIVATE`)
não foi recusada: regex de seleção do oráculo não casa `PROCEDURE x PRIVATE:`,
portanto procedimento decodificado sem oráculo e sem validação comportamental.

No corpus: 812 SAME, 0 DIFF (578 funções, 192 `dvbb01`, 42 `dvrt01a/02a`),
22 procedures decodificadas e 15 `no_oracle`: 14 procedures
`pi-seta-return-value` originadas de include e função `dvcr11:limpa-texto` sem
par de basename. O oráculo `.p`/`.w` só é usado quando o basename é único. O
summary final do corpus registra 3.274 recusas de procedure (resultados de
decode, não nomes canônicos únicos); forma sem `NO-UNDO` é motivo majoritário.
Summaries finais: corpus SHA-256
`317B7ADD18AB9A2C9D2C9B1D19E777C097C9117C4053475ADE6A5A5A7A3437EA`; holdout
SHA-256 `E1B315F23FF2517F88263B012831532BCD570B3CD6B386F11A74C7941425AA60`.

O gate executa `RUN` e reseta `RETURN-VALUE`; enquadra escalares com
`U/V<len>`. Timeout é detectado por `ETIME` — antes, laços interrompidos
podiam coincidir e contar como SAME, afetando somente sintéticos com timeout.
O oráculo adapta `LIKE` para `AS`; `INITIAL` e `FORMAT` não foram validados.
Após revisão supervisora, robustez inclui validações por opcode, revisita e
sobreposição de nós, budget de 1024 nós/64 KiB. Limite de string TXS é apenas
EOF do arquivo; limite de segmento não foi comprovado.

Escopo provado: procedures internas `NO-UNDO` com parâmetros `INPUT`, `OUTPUT`
ou `INPUT-OUTPUT`, e `RETURN` com ou sem valor, nos casos testados. Sem
parâmetro, sem `NO-UNDO`, `RUN` e referências globais seguem recusados. `Pv`
(`PRIVATE`) foi decodificada, mas sem oráculo e não validada: regex de seleção
não casa `PROCEDURE x PRIVATE:`. Resultados não demonstram descompilação geral;
produto continua reconstrutor parcial e Fase 1 permanece aberta, sem promoção ou release.

## 2026-11-12 — stage/25-run — Etapa 25: decoder v10 (RUN interno, RETURN-VALUE, procedures sem área)

Regra derivada em `expr-25`, `expr-25b` e `expr-25c`; patch v10 sobre v9.
Descoberta: o link dos argumentos pode encadear registros avaliáveis depois do
fim do comando; 18 casos do corpus antes recusados como `dangling` passaram a
ser aceitos estruturalmente. Parser `RUN` permanece restrito a nome CHARACTER
constante que identifique exatamente uma procedure interna, assinatura e
argumentos compatíveis. `RUN` externo, dinâmico/VALUE, handle `0x202f`,
`NO-ERROR` (`0x12f`), conversão de tipo e áreas/extent não suportados são
recusados. Adicionado `RETURN-VALUE` (`0xc3`, aridade zero) e término de corpo
para procedure sem áreas (`f4=f5=0`, campos de registro validados). Fontes
geradas continuam CP850; dependências RUN ausentes ficam explícitas no relatório.

Regra congelada antes de holdout-25: `expr-25/decode-rule-v10.py`, SHA-256
`8B2C605BEB9ED35A5868B34F334136EAC8B6F0F70B83B8D18B26B974182B3421`.
Igualdade opt-in v10: `expr-25`, `expr-25b`, `expr-25c`, holdout-25, conjuntos
anteriores e corpus passaram; inclui procedimentos, recusas/motivos e inventário.

R1/R2: casamento do alvo RUN segue `lower()` da regra congelada, não `casefold()`
(`ß` não equivale a `ss`). RUN exige tipo externo da raiz igual ao descritor para
todos modos. R2 amplia coerência em `expr()`: string `0x98` exige CHARACTER (1);
chamada `0xED` exige retorno da assinatura do callee. Ambas checagens passaram
preflight: 236 strings/0 divergências; 31 chamadas/0 divergências.

Preflight v10 instrumentado cobriu 840 arquivos, 429 funções e 142 procedures
aceitas (571 unidades). Constantes `0x25`: 1007 nós, 16 pares divergentes;
referências `0x22`: 1358 nós, 4 pares divergentes. Todos foram `(externo 5,
interno 4)`, compatível com promoção implícita INTEGER→DECIMAL. R2g aceita
somente igualdade de tipos ou esse par; demais pares recusados. Preflight
encontrou zero pares divergentes fora dessa lista. Coerência também recusa o
repro supervisor (RUN INPUT, raiz INTEGER 4, literal LOGICAL 3) e variantes
análogas com referência. String `0x98` permanece CHARACTER; chamada `0xED`
permanece tipo de retorno da assinatura; RUN permanece tipo raiz igual ao
descritor. Operadores com tipo efetivo não foram checados nem alterados.
Scanner/meta: `%LOCALAPPDATA%\Temp\opencode\e25-preflight-expression-r2d.*`.
Regra congelada v10 não alterada; todas checagens R2g intencionais, somente
mais recusas, preservando promoção DECIMAL←INTEGER observada.

Corpus: 882 SAME, 0 DIFF; 28 procedures decodificadas. Três além das 25 da v9:
`dvcs04:main`, `dvcs04at:main`, `es00121:pi-excel-estilo`. Todas registram RUN
para procedures não reconstruídas em `missing_dependencies`; não são validadas
no gate de comportamento. Corpus mantém 18 `no_oracle`. Após ajuste de ordem
de validação (mesma semântica em entradas válidas), gate final em
`gate-product-v10-r2g-final/gate-summary.json`, SHA-256
`EFD651EAD5AEAE836C22640A8DCDEA0E19F1DD1AD44FA51A112491F43FBB9300`.
Saída original solicitada `gate-product-v10-r2g/gate-summary.json`: SHA-256
`42B11A54ED2F4BFC94F3E482DC0C7060E766063AC984CCD617BABD77BCF3A3BC`.

Holdout-25: 352 SAME, 0 DIFF; 10 recusas; nenhuma aceitação indevida observada.
Recusas cobrem alvo externo, VALUE, handle, NO-ERROR, incompatibilidade de tipo
e referência fora do frame; quatro recusas conservadoras do bloco STORE para
destino UNDO em procedure NO-UNDO. Resumo final R2 em
`gate-holdout25-v10-r2g-final/gate-summary.json`, SHA-256
`B6F456C22509B2892DF0292B3CEAFF66D72952919E42D090F1C27778E76A9504`.
Saída original solicitada `gate-holdout25-v10-r2g/gate-summary.json`: SHA-256
`23787EB278E6514F03F259CE486408F9282910245901F3147B57879E94682DFF`.
Primeira execução em `gate-holdout25-v10/` não forneceu `oracle_filename` e
resultou em 0 chamadas/no-oracle; saída preservada, não usada como evidência.

Limites: comportamentos das três novas procedures do corpus não foram
validados por dependências faltantes; links para registros futuros são aceitos
somente no padrão estrutural congelado. OpenEdge recebeu apenas fontes geradas
e harnesses batch em temp isolado; `.r` nunca executado. Suíte completa e
checks finais executados após atualização documental: igualdade opt-in, suíte
completa e ambos os gates R2g passaram; contagens/hashes nos artefatos R2g-final. Fase 1 aberta,
sem commit ou promoção.

R3 (2026-11-13): adicionado preflight de tipos efetivos inferidos para operadores
lógicos, comparações e aritmética coberta; `RETURN-VALUE` e operadores passam por
checagem do tipo externo contra tipo inferido. Mantida regra v10 congelada,
SHA-256 `8B2C605BEB9ED35A5868B34F334136EAC8B6F0F70B83B8D18B26B974182B3421`.
Comparação direta R3 vs R2g-final: corpus sem mudanças de decoded/refused/motivo
(28 procedures decoded, 3268 refused; funções 20 decoded/1 refused); holdout sem
mudanças (13 procedures decoded/10 refused; função 1 decoded). Gates: corpus 882
SAME/0 DIFF; holdout-25 352 SAME/0 DIFF. Nenhuma função/procedure mudou status ou
motivo de recusa. Corpus summary `gate-product-v10-r3b/gate-summary.json`, SHA-256
`4D8B7CFF2A9D8DF27BC64228F0492747CEA1407342C16B6E286FFA6170838C9E`.
Holdout summary `gate-holdout25-v10-r3/gate-summary.json`, SHA-256
`80DB2BB41F35C8C9148E7922FD80993AE23C0E273C515846161445A7845348D9`; subset
reproduzido dos 12 R-code listados no summary R2g-final, `oracle_filename=source.p`.
Uma execução exploratória inicial com todos 36 `.r` sob holdout aplicou cada
oracle a três perfis e não é evidência; resumo preservado em
`gate-holdout25-v10-r3-all36-exploratory/`. Suíte `test_function_gate` com OpenEdge: Ran 66 tests;
OK. Fase 1 aberta, sem commit ou promoção.

R4 (2026-11-13; correção após reprovação R3): `_run_name()` agora exige tipo
externo CHARACTER (1), payload CHARACTER (1), aridade/forma de constante e
limites de segmento do pool. Fixture corrigida para raiz/payload (1,1); testes
negativos cobrem raiz 4/5, aridade inválida, offset e comprimento fora do pool.
Regra congelada v10 preservada, SHA-256
`8B2C605BEB9ED35A5868B34F334136EAC8B6F0F70B83B8D18B26B974182B3421`.

Preflight anterior à edição: 278 avaliações de expressão-alvo RUN em 445 arquivos
do corpus, 12 R-code holdout-25 e `expr-25`, `expr-25b`, `expr-25c`; 274 nós
constantes `0x25`, todos externo/interno `(1,1)`; quatro alvos não constantes já
recusados `(1,0)` (um nó `0x22`, três `0x00`); zero divergência de tipo/forma entre
82 avaliações associadas a procedures atualmente `decoded`. Resumo bruto:
`stage25-r4-preflight.log`, SHA-256
`0D3B9D6F673C18F636BC062512F4ACF558BCD66B3FC9472333353491A8C6683A`; JSON integral
`stage25-r4-preflight.json`, SHA-256
`CB48AC054E8758DEAAEE1CE50C929285FEE8F728274326216E1E292D39901D48`.

Gates R4: corpus 882 SAME/0 DIFF; procedures 28 decoded/3268 refused; functions
20 decoded/1 refused; 29 compilations. Summary `gate-product-v10-r4/gate-summary.json`.
Holdout-25 352 SAME/0 DIFF; 13 procedures decoded/10 refused; function 1 decoded;
11 compilations. Summary `gate-holdout25-v10-r4/gate-summary.json`.
Comparação unitária vs R2g-final e R3: zero alteração de status ou motivo em
3317 unidades corpus e 24 unidades holdout. `stage25-r4-comparison.json`.

Prova holdout: 14 unidades decodificadas; 352/352 chamadas SAME; 10 recusas
registradas individualmente com oráculo e motivo. Quatro recusas de STORE são
conservadoras para formas ABL RUN OUTPUT; seis apontam alvo externo/dinâmico,
NO-ERROR, handle, referência global/fora de frame ou assinatura incompatível.
Recusas não têm comparação comportamental, pois gate não gera fonte reconstruída
para unidade recusada; fonte oracle só permite classificar forma sintática, não
provar equivalência semântica. `stage25-r4-holdout-proof.json`. SHA-256 dos dois
gate summaries, comparação e prova holdout: `stage25-r4-manifest.json`.

Ressalva corrigida: RUN para procedure interna sem reconstrução pode ser aceito
estruturalmente e listado em `missing_dependencies`; comportamento segue não
validado. RUN externo/dinâmico permanece recusado. Fase 1 aberta, sem commit ou
promoção.

## 2026-11-12 — stage/24-undo-procedures — Etapa 24: decoder v9 (áreas UNDO, INITIAL de parâmetros)

A v8 em `main` tinha falsa tradução: descartava `INITIAL` de parâmetro (ex. `DEFINE OUTPUT PARAMETER r AS INTEGER NO-UNDO INITIAL 4`). Reproduções `expr-24e/pi_out` e `expr-24e/pi_chr`. Defeito corrigido nesta etapa; release v0.1.1 usa decoder v7 e não contém suporte a procedures, portanto não inclui esse defeito.

Pesquisa identificou duas áreas de armazenamento por bloco, NO-UNDO e UNDO. Registro de nome fornece frames explícitos em `+78/+80` e contagem de áreas `+84`; trailers separados `f4/f5`. A lista de INITIAL da área UNDO inicia em `w0-3`, contém entradas `[len][bytes]`, `0xfd` representa `?` e lista termina em byte zero. Locais UNDO são emitidos sem `NO-UNDO`; procedure sem parâmetro aceita, usando frames do registro. Regra v9 SHA-256 `2B24F0AEB0D348EAA39191F61190507ED79F2E0A52195C818F81CC50DF2B6D21`, congelada antes do holdout-24.

Holdout-24: 86 SAME, 0 DIFF; 7 recusas corretas, 0 aceitações indevidas. Casos recusados incluem duas referências globais, `RUN`, `EXTENT`, `INITIAL DATE`/`DECIMAL` em área UNDO e função com local UNDO; uma recusa conservadora `h_mix`. Gate corrigido: `RUN` sem parênteses quando procedure não tem parâmetros; extração de oráculo por balanceamento de blocos, aceitando `PROCEDURE x.`/`END.` e recusando rotina aninhada; regex `LIKE` não consome ponto final; vetores CHARACTER de 40, 120 e 260 caracteres, cobrindo ramos de comprimento ausentes nos vetores anteriores.

Corpus: 882 SAME, 0 DIFF; 25 procedures decodificadas. `es0001rp:calcula-linhas` validada contra `referencias/es0001rp.p`. 17 `no_oracle`: 15 anteriores + `es0001ttrp:calcula-linhas` e `es0002rp:calcula-linhas`, sem `.p`/`.w` de mesmo basename. Gate recusou milhares de procedures conservadoramente; gargalos por contagem de recusas: registro sem área (1292, UI), base não encontrada (633), comandos não suportados, `RUN` (176), handlers explícitos e tipo 10. Contagens são ocorrências de recusas, não universo de formas únicas.

Rodada 2b substituiu balanceamento por regex por leitura de comandos ABL no texto mascarado, com terminadores `.`/`:` seguidos de whitespace/EOF; colon de atributo e decimais internos não encerram comando. Comparação textual contra implementação anterior nos oráculos `dvbb01.p`, `dvrt01a.w`, `dvrt02a.w`, `es0001rp.p`: inventário de 57 cabeçalhos; 37 extrações idênticas, 20 slices diferentes. Diferenças reportadas ao supervisor; baseline é implementação anterior, não corpus independente congelado.

Rodada 3 também aborta extração quando qualquer comando após cabeçalho começa por `PROCEDURE` ou `FUNCTION`, terminado por `:` ou `.`; cobre `FORWARD` e lookalikes como `RUN proc-x`, `my-procedure` e `obj:PROCEDURE`.

Summaries rodada 3: `gate-product-v9-r3/gate-summary.json` SHA-256 `4256F1F548297174557C66698F78FFC182AFBFE200B77DF9E5B879FE8588C8FA`; `gate-holdout24-v9-r3/gate-summary.json` SHA-256 `122A4C6C49E4A1DD0F6D4F856EE23E75A4044870B5ADAD8CB0606F56EE5AAA63`. Suíte completa: 588 testes, 10 opt-in ignorados. Fase 1 segue aberta. Limite real do segmento TXS continua não comprovado; literais limitados ao arquivo. Esta etapa não prova reconstrução geral.
