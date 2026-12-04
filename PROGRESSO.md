# Progresso — Progress R-Code Decompiler

Atualizado: 2026-12-02.
Documento de continuidade para o agente de Build.
Escopo e critérios oficiais: PRD.md e AGENTS.md.

## 1. Estado atual

- Etapa 55 (`stage/55-readable-output`, Fase 1, sem commit, sem push, sem PR até veredito do supervisor; decoder v14, `function_decoder.py`, regra congelada e `gate-product-v14` inalterados; sem bump de versão). Pedido do usuário com `cp0416rp.r` (amostra local): `.p` de 6.505 linhas, 2.150 candidatos de texto em 3 linhas cada, muitos com nomes colados. Mudanças: (1) `.p` documental sem lista de candidatos; mantém cabeçalho com `Result`, procedures (recuperadas ou `BODY NOT RECOVERED`) e a linha `TEXT CANDIDATES: N extracted to the companion .textos.txt`; (2) `<nome>.textos.txt` em CP850 estrito, gravado pelo escritor existente; caractere fora de CP850 vira `\uXXXX` com `raw_hex` na linha e aviso no JSON, nunca `?`; agrupamento heurístico declarado no cabeçalho (`text_candidates.py`, regras fixas; nomes colados não são separados); (3) proveniência intacta no JSON (`r_code_metadata.text_evidence`, com offset, end_offset, encoding, confidence, raw_hex; teste byte a byte contra `extract_text_evidence`); JSON registra `reconstruction.text_candidates_path` (nome relativo ao relatório, para ser reprodutível), `text_candidates_sha256` e `text_candidates_count`; (4) formatador ABL (`abl_format.py`) aplicado só na montagem do `.p` em `reconstruction.py` (4 espaços por nível; `DO:`/`REPEAT:`/`FOR`/`CASE`/`WHEN`/`OTHERWISE`/`IF ... THEN DO:`/`ELSE DO:`/`PROCEDURE`/`FUNCTION`); falha fechada (código original mantido e aviso em `WARNINGS` e em `reconstruction.abl_format`); igualdade de não-whitespace e de literais é verificada dentro da função e em teste; (5) CLI, serviço (`InspectionResult.text_path`), GUI (log e exportação de `.textos.txt` ao lado do JSON, sem sobrescrever) e self-test (`text_candidates` em `self-test.json`) gravam/registram o arquivo; `homologate.ps1` confere o hash; `homologation_report.py` exige `text_candidates`. Verificações: suíte padrão `Ran 738 tests in 155.791s`, `OK (skipped=23)`; `compileall` exit 0; `git diff --check` exit 0; grep de imports de rede em `src`, `tests`, `packaging`: nenhum; corpus (445 `.r` de `referencias/`, só bytes, sem execução): 0 erros, 472 unidades formatadas = 472 decodificadas, 0 recusadas, 472 verificações de assinatura, 418.806 candidatos, 146 escapados. Gate `gate-product-v14` reexecutado (`--function-behaviour-gate`, DLC122, WRKDIR próprio `C:\temp\oe-gate55-wrk`): `calls` SAME 2420 / DIFF 0 / SAME-ERROR 0; `behaviours` same 252 / no-oracle 218 / dependency-not-decoded 2; `compiled` 164; 4097 unidades com status, motivo, offset e oráculo idênticos ao baseline `stage37-batch-programs\gate-product-v14`. Diferença única por arquivo: `compilation/r_code_sha256` (164 arquivos), com mesmo `reconstructed_p_sha256` e mesmo tamanho; não é mudança de código: duas execuções do mesmo arquivo com o mesmo código deram SHAs diferentes (`f1e03e5e…` e `56094559…`), ou seja, o `.r` compilado varia entre execuções. Opt-in (`PROGRESS_R_EVIDENCE_GATE=1`, `PROGRESS_R_OPENEDGE_DLC=C:\Progress\DLC122`) `Ran 738 tests in 407.443s`, `OK (skipped=1)`. Build `build_release.ps1` exit 0 (`Product version verified ... = 0.5.4`, versão já vigente em `pyproject.toml`); `--self-test` local `pass`; Sandbox `Homologation passed` (6/6 passos; instalador sha256 `1106920fd75f1a81929aba523503796a0135743d4cc4f4babaad31ddc17b6239`). Evidências: `C:\Users\daniel_trajano\Documents\progress-r-evidence\stage55-readable-output\` (`manifest.tsv` com SHA-256). Ressalvas da revisão do supervisor, tratadas: (a) o `.p` diz `companion .textos.txt` de forma genérica; o nome real (com sufixo no `suffix`) fica em `reconstruction.text_candidates_path` do JSON; (b) `ELSE IF ... THEN` é tratado como `IF` (corpo indentado; teste `ElseIfTests`, com `ELSE IF ... THEN` simples e com `DO:`/`END.`, ambos com prova de assinatura); (c) gate com texto formatado (`scripts` fora do produto, `format_abl` aplicado na fronteira do decoder, mesmo DLC122, WRKDIR próprio `C:\temp\oe-gate55-fmt-wrk`): `calls` SAME 2420 / DIFF 0 / SAME-ERROR 0; `behaviours` e `compilations` (`compiled` 164) iguais ao baseline; 4097 unidades com status, motivo, offset e oráculo idênticos; formatados 472, recusados 0. Diferenças por campo esperadas ou não reprodutíveis: `abl` 472 e `reconstructed_p_sha256` 164 (texto formatado), `harness_sha256` 252 (harness deriva do texto), `r_code_sha256` 164 (não reprodutível), `r_code_size` em 4 arquivos (tamanho do binário compilado muda; compila, sem DIFF; observação). Limites: formatador cobre só o render do decoder (FUNCTION/PROCEDURE); o caminho ASSIGN-family (`assign_generator.py`) não foi reindentado; grupos de texto são heurísticos; o `.p` segue `PARTIAL NON-COMPILABLE`; testado só em Windows 11 (Sandbox, build 26100).
- Etapa 53 (`stage/53-report-readability`, relatório final reorganizado para leitura humana; PR #122 → `dev`, merge commit `8648d62`; PR #123 (merge commit `7d249d8`); commits `1c0f63a docs(report): reorganize final report for readability` e `acd8811 docs(report): mark v0.5.4 published and refine glossary`; registro pendente, feito na Etapa 55; sem mudança de código do produto, sem release).
- Etapa 54 (`stage/54-download-button`, registro pendente, feito na Etapa 55; sem mudança de código do produto, sem release). Commit `05538e9 docs(readme): highlight installer download button`: `README.md` e `README.en.md` (+28/−4) com o botão de download do instalador em destaque. PR #124 → `dev` (merge commit `15ede50`); PR #125 de `dev` (merge commit `8c45d6a`, estado atual de `dev` e `main`).
- Etapa 52 (`stage/52-app-icon`, ícone do aplicativo + release v0.5.4; PR → `dev` aberto, sem merge, tag ou release nesta fase; publicação da v0.5.4 depende de autorização do usuário). Ícone: fonte editável `packaging/icon/progress-r-inspector-icon.vectorcraft` (VectorCraft) e exportação `packaging/icon/progress-r-inspector-icon.svg`; PNGs `packaging/icon/icon-<16..256>.png`. `packaging/make_icon.py` (stdlib) gera `packaging/icon/progress-r-inspector.ico` e a cópia `src/progress_decompiler/assets/progress-r-inspector.ico` (ICO com PNGs embutidos, determinístico; `--check` falha se desatualizado); ambos versionados. Aplicado: `progress_r_inspector.spec` (`icon=` do exe; `datas` com o `.ico`), `installer.iss` (`SetupIconFile`, `UninstallDisplayIcon`), `gui/app_icon.py` + `app.py` + `MainWindow` (ícone da janela). `verify_release.py`: allowlist de `datas` com o `.ico` e exigência de `icon=`. `pyproject.toml` package-data `assets/*.ico`. Testes novos: `tests/test_app_icon.py` (8 testes: estrutura do ICO e bytes dos PNGs, determinismo, rejeição de PNG errado, `--check`, wiring spec/installer, `QIcon` não nulo e janela com ícone). Versão 0.5.4 (`pyproject.toml` fonte única; `installer.iss` fallback; texto "Sobre"); programa e métricas iguais à 0.5.3 (decoder v14; 452 procedures + 20 funções; `gate-product-v14` 2420 SAME, 0 DIFF; `same` 252 = 28 + 224). Verificações (logs e SHA em `C:\Users\daniel_trajano\Documents\progress-r-evidence\stage52-icon\` e `release-0.5.4\`): suíte padrão `Ran 720 tests in 131.891s`, `OK (skipped=23)`; `compileall` exit 0; `git diff --check` exit 0; build `build_release.ps1` exit 0 (`Product version verified ... = 0.5.4`); exe e setup com `RT_GROUP_ICON` (7 entradas, 16 a 256 px) byte-idênticas aos PNGs; `--self-test` `status pass`, `result_class metadata`, `source_encoding cp850`; Sandbox `status: pass` no instalador final (sha256 `714f27d9…0cb5`), `wsb list --raw` vazio antes e depois. Limites: testado só em Windows 11 (Sandbox, build 26100); binários não assinados (SmartScreen); não é descompilador geral.
- Etapa 51 (`stage/51-release-0.5.3`, release v0.5.3; publicada: PR #118 → `dev` (merge commit), PR `dev` → `main` (merge commit), tag anotada `v0.5.3`, GitHub release `latest`, não prerelease; supervisor `APROVADO COM RESSALVAS`; usuário autorizou publicar). Produto igual à 0.5.2: nenhuma mudança de código do produto, só a versão. Mudanças: `pyproject.toml` 0.5.3 (fonte única); `packaging/installer.iss` (fallback `AppVersion`); `gui/main_window.py` (texto "Sobre"); READMEs (badge, comando de build, seção Release 0.5.3, suíte); `docs/relatorio-final.md` e `docs/final-report.md` (linha `v0.5.3`, publicada); este registro e o histórico. Métricas inalteradas: decoder v14; 452 procedures + 20 funções; gate `gate-product-v14` (3317 unidades, 390 `.r`): 2420 SAME, 0 DIFF; `same` 252 = 28 observáveis + 224 sem lógica observável. Verificações: suíte padrão `Ran 712 tests in 155.863s`, `OK (skipped=23)`; opt-in (`PROGRESS_R_EVIDENCE_GATE=1`, `PROGRESS_R_OPENEDGE_DLC=C:\Progress\DLC122`) `Ran 712 tests in 342.949s`, `OK (skipped=1)`; compileall exit 0; `git diff --check` exit 0; grep de imports de rede em `src`, `tests`, `packaging`: nenhum (só o nome de variável `requests` em `inspection_service.py`). Build local `build_release.ps1` exit 0 (`Product version verified ... = 0.5.3`): `progress-r-inspector.exe` FileVersion e ProductVersion 0.5.3; setup ProductVersion 0.5.3 (FileVersion do setup vazio na leitura do `VersionInfo`). Assets: `progress-r-inspector-setup.exe` 47 886 314 B, sha256 `d1d46c398e71068696bfff8bfa918ee7ac3dbec9bb6368ee09a6387393fcd064`; `progress-r-inspector.exe` 45 993 507 B, sha256 `8cf72a7925d8ef297eea21fadcdc913311efe2dde2346267b76345723c9f1dd2`. Smoke: `--self-test` `status pass`, `result_class metadata`, `source_encoding cp850`; CLI em `referencias\dvac01a.r`: `.p` CP850 estrito, sem `BEHAVIOUR`/`unvalidated`, `Result: PARTIAL NON-COMPILABLE`. Homologação Windows Sandbox do instalador: `status: pass` (Windows 11, build 26100); `wsb list --raw` vazio antes e depois. Pendências: as da 0.5.2 (Windows 10, assinatura digital, homologação por usuários). Evidência: `C:\Users\daniel_trajano\Documents\progress-r-evidence\release-0.5.3\` (`manifest.tsv`, `logs\`, `assets\`, `smoke\`, `homologation\`, `RELEASE_NOTES.md`).
- Etapa 50 (`stage/50-closeout`, fechamento do projeto; só docs). Entrega: relatório final `docs/relatorio-final.md` (pt-BR) e `docs/final-report.md` (en) com o status de cada RF do PRD §6, critérios do PRD §11, fases do §12 e definição de pronto do §14, com origem e limite de cada item; estado do decoder e por que a expansão foi encerrada (Etapas 34–44); onde retomar; pendências que dependem do usuário (Windows 10, assinatura digital, homologação por usuários, utilitários de banco opcionais); procedimentos de teste, build e release. Classe final do produto: inspetor com reconstrutor parcial; o gate de descompilação funcional do PRD é atingido só no subconjunto testado; a alegação de "descompilador" não é permitida (PRD §14). Links no README (PT/EN) e §6 atualizado. Verificações e PR: ver manifesto da etapa (`progress-r-evidence\stage50-closeout\`).
- Etapa 49 (`stage/49-ci-hardening`, PR #115 → `dev`, aprovado pelo supervisor com ressalvas e mesclado em `dev` por merge commit `1acd2f9`; branch local e remota apagadas; sem mudança de código do produto, sem release). Escopo: R2 e R4 da Etapa 48 (§4). **R2 atribuída** (`ci-B` / `ci-C` em `C:\Users\daniel_trajano\Documents\progress-r-evidence\stage49-ci-hardening\`): exe do CI de `dev` (run `46909646451`, 49 096 978 bytes) × exe local (45 994 294 bytes): diferença 3 102 684 bytes; ~2,65 MB comprimidos vêm de `libcrypto-3-x64.dll` (clen 2 172 567; ulen 6 946 448) e `libssl-3-x64.dll` (clen 480 664; ulen 1 296 520), OpenSSL 3.5.9 do PATH do runner (Git for Windows, MySQL, OpenSSL, PHP etc.). Mecanismo: `PyInstaller/utils/hooks/qt/__init__.py` (linhas 650–790) coleta as DLLs quando o Qt expõe o backend `openssl`; no runner `QSslSocket.availableBackends()` = `['cert-only','openssl','schannel']` e no local (probe `qt_ssl_probe.out`) = `['cert-only','schannel']`. Correção (commit `a4eb347`): o build remove do PATH as entradas com DLLs OpenSSL (run `47093160995`: exe 46 443 156 bytes). Segunda parte (commit `f141992`): CPython 3.13.17 → **3.13.3** (igual ao local; no TOC do PyInstaller, `python313.dll`, `libcrypto-3.dll` e `VCRUNTIME140*.dll` passam a ter `clen`/`ulen` iguais aos do local; `libcrypto-3.dll` 3.0.16 como no local): run `47094241755`, exe 46 112 882 bytes. Resíduo final (run `47096126333`, head `0349596`): exe CI 46 113 222 bytes × local 45 994 294 bytes = **118 928 bytes**; no TOC, a diferença restante está em `ucrtbase.dll` (clen 515 878 → 650 297) e `api-ms-win-*` (`pyi_diff.log`). Atribuição desse resíduo ao SO do runner (Windows Server 2025, 10.0.26100 × Windows 11 local) é **hipótese não provada**: o TOC não registra o caminho de origem e o log do build não o mostra; não corrigido. Decisão: Python 3.13.3 nos dois jobs; custo: patch de segurança 3.13.3 no CI de teste (release segue do build local, que já usa 3.13.3). **Actions por SHA de commit** (resolvidas com `gh api repos/<dono>/<repo>/git/ref/tags/<tag>`, tags leves): `actions/checkout` v4 = `11d5960a326750d5838078e36cf38b85af677262`; `actions/setup-python` v5 = `a26af69be951a213d495a4c3e4e4022e16d87065`; `actions/upload-artifact` v4 = `ea165f8d65b6e75b540449e92b4886f43607fa02`. **Hashes pip**: `packaging/build-requirements.txt` (13 pins, sha256 de wheels win_amd64/cp313 baixadas com `pip download --no-deps --only-binary=:all: --platform win_amd64 --python-version 3.13` em temp; 13/13 batem com o JSON do PyPI) e `packaging/test-requirements.txt` (PySide6 6.9.0 e família, 4 pins; antes `PySide6>=6.7` sem pin); CI com `pip install --require-hashes`; `pip install --upgrade pip` removido do job tests. Limites: `pip install --no-deps .` ainda faz build isolation (setuptools não pinado no job tests); sem `--require-hashes` para o próprio projeto. Verificações locais: suíte padrão `Ran 712 tests in 144.882s`, `OK (skipped=23)`; compileall exit 0; `git diff --check` exit 0 (working tree e índice); grep de rede (`urllib|http|socket|requests|ssl|ftplib|smtplib|xmlrpc|httpx|aiohttp`) em `*.py` de `src`, `tests`, `packaging`: 0 ocorrências. CI (PR #115): run `47093160995` (head `a4eb347`): success, Tests `Ran 712 tests`, `OK (skipped=51)`, Build success, self-test `pass`; run `47094241755` (head `f141992`): success, Tests `Ran 712 tests in 55.380s`, `OK (skipped=51)`, Build success, self-test `status=pass result_class=metadata source_encoding=cp850`, Python 3.13.3. Incidente sem efeito no repo: pasta literal `%EV%` criada por variável não expandida, movida para a evidência e removida (ver manifesto). Limites: CI continua interno (não assinado, não é release); o commit `e8acd73` (pins e hashes, sem diagnóstico) não teve run próprio, só o HEAD de `a4eb347` em diante; o run de `dev` 9b1d3c6 foi a base da comparação.
- Etapa 48 (`stage/48-ci-build`, CI gera artefatos internos de build; PR #114 mesclado em `dev` por merge commit, após supervisor `APROVADO COM RESSALVAS` e CI verde no HEAD final; branch removida). Fase 2 (ajustes): runner pinado em `windows-2025` nos dois jobs (`ci: pin windows runner image`); docs alinhadas (README sem a frase antiga "build não roda no CI"; pendências §4). Entregas: job `build` em `.github/workflows/ci.yml` (`needs: tests`, `windows-2025`, Python 3.13) com `packaging/build-requirements.txt` (versões do build local 0.5.2: PyInstaller 6.13.0, PySide6 6.9.0, setuptools 80.3.1, packaging 25.0, numpy 2.4.6, pywin32 312 e demais); Inno Setup 6 da imagem do runner (`ISCC`); `build_release.ps1` sem alteração; `verify_release.py --product-exe`; `--self-test` do exe sobre entrada sintética ASCII gerada no próprio runner (não é R-code; nunca `referencias/`); `SHA256SUMS.txt` no formato da release; upload `progress-r-inspector-ci-<sha>` com retenção de 7 dias. Permissões `contents: read`; sem segredos; nenhuma release. Falha no primeiro CI (run `46899237228`): `ModuleNotFoundError: pkg_resources` no venv limpo (altgraph 0.17.4); corrigido pinando `setuptools==80.3.1`. Commits: `docs(progress): record v0.5.2 publication`, `build(ci): build portable exe and installer on windows CI`, `fix(ci): pin setuptools for PyInstaller build job`, `build(ci): pin packaging and log frozen build env`, `fix(ci): drop misleading Inno file version log line`, e o de registro. Verificações locais: suíte padrão `Ran 712 tests in 134.169s`, `OK (skipped=23)`; compileall exit 0; `git diff --check` exit 0; sem imports de rede em `src`, `tests` e `packaging`; `build_release.ps1` exit 0 em duas execuções (`Product version verified ... = 0.5.2`), SHA-256 diferentes entre si. CI do código final (run `46906351946`, head `68eb5fc`): Tests `Ran 712 tests in 35.943s`, `OK (skipped=51)` (skips = 23 locais + 1 `test_phase1_acceptance` + 21 de corpus + 6 de evidência retida, como na Etapa 46); Build concluído com sucesso; self-test `status=pass`, `result_class=metadata`, `source_encoding=cp850`. Versões: CI PyInstaller 6.13.0 (igual ao local), PySide6 6.9.0 (igual), pip freeze dos 13 pins igual ao local; Python 3.13.17 no CI vs 3.13.3 local; Inno Setup 6.7.1 no CI vs 6.5.4 local. Binários: não reprodutíveis (3 SHA no CI para o mesmo código, 2 SHA no local); exe do CI ~3,1 MB maior que o local (causa não identificada; não testada). Limites: artefatos internos, não assinados, Windows Server 2025 runner (image `windows-2025-vs2026` 20261123.321.1), sem Sandbox; o self-test prova o pipeline (`metadata`), não decodificação. Evidência: `C:\Users\daniel_trajano\Documents\progress-r-evidence\stage48-ci-build\` (`manifest.tsv`, logs, SHA-256 e runs de CI).
- Etapa 47 (`stage/47-release-0.5.2`, release v0.5.2; publicada: PR #112 → `dev` (merge commit), PR `dev` → `main` (merge commit), tag anotada `v0.5.2`, GitHub release `latest`, não prerelease; supervisor `APROVADO COM RESSALVAS`; usuário autorizou publicar). Commits: `aa6459b chore(release): prepare v0.5.2` (CI run `46894511936` verde) e o commit de ajuste de notas/status (`docs(release): align v0.5.2 notes and status`); binários não reconstruídos após o build. Verificações: suíte padrão `Ran 712 tests in 128.787s`, `OK (skipped=23)`; opt-in `Ran 712 tests in 342.060s`, `OK (skipped=1)`; compileall exit 0; build exit 0; homologação Sandbox `pass`. Versão 0.5.2 em `pyproject.toml` (fonte única), `packaging/installer.iss` (fallback), `gui/main_window.py` (texto "Sobre", com teste que o compara ao pyproject). Decoder v14 e `gate-product-v14` inalterados; métricas iguais à 0.5.1 (452 procedures + 20 funções; 2420 SAME, 0 DIFF; 252 `same` = 28 observáveis + 224 sem lógica observável). Conteúdo: versão no `.exe` portátil, guia de uso, CI (Etapa 46). Resultados e hashes: `C:\Users\daniel_trajano\Documents\progress-r-evidence\release-0.5.2\`.
- Etapa 46 (`stage/46-product-polish`, mesclada: PR #111, merge `6f9d593`; Fase 4 do PRD, itens sem dependência externa). Entregas: (a) recurso de versão no `progress-r-inspector.exe` gerado de `pyproject.toml` por `packaging/version_info.py`, chamado por `build_release.ps1` (sem versão copiada à mão); `verify_release.py --product-exe` falha se FileVersion ou ProductVersion divergir; lido pelo `FileVersionInfo`: `0.5.1`. (b) Guia de uso `docs/guia-de-uso.md` (pt-BR) e `docs/user-guide.md` (en), linkados dos READMEs; cada afirmação conferida no código e na GUI. (c) CI `.github/workflows/ci.yml` em `windows-latest`, Python 3.13, push e PR em `dev` e `main`: compileall, suíte padrão e `git diff --check` em PR; build e instalador fora do CI (próximo passo). (d) 21 testes que leem `referencias/` pulam com motivo quando o arquivo falta (`tests/reference_corpus.py`); com corpus nada mudou e nenhuma asserção foi enfraquecida. Verificações: suíte padrão `Ran 711 tests in 127.737s`, `OK (skipped=23)`; opt-in (`PROGRESS_R_EVIDENCE_GATE=1`, `PROGRESS_R_OPENEDGE_DLC=C:\Progress\DLC122`) `Ran 711 tests in 350.209s`, `OK (skipped=1)` (ambas após o teste de fallback do `AppVersion`, +4 testes); clone sem `referencias/` `Ran 707 tests in 88.887s`, `OK (skipped=45)` medido antes desse acréscimo (antes da etapa: 21 erros/falhas); compileall exit 0; `build_release.ps1` exit 0 com `Product version verified ... = 0.5.1`; `--self-test` do exe `pass`; homologação Windows Sandbox do instalador `status: pass`, com `wsb list --raw` igual antes e depois (`WindowsSandboxEnvironments: []`, sem ambiente residual). CI do PR #111: primeira rodada (`2d87754`, run `46869580593`) falhou por timing de um teste de GUI, corrigido em `a2c4e1d`; run final verde no HEAD de código `46378cb` (run `46870803554`): `Ran 707 tests in 36.311s`, `OK (skipped=51)`; o commit de fallback `93efae4` tem run verde próprio (`46873120655`): `Ran 711 tests in 39.598s`, `OK (skipped=51)`. Commits da etapa, em ordem: `ab654b7`, `5fa59fa`, `71951cd`, `2d87754`, `a2c4e1d`, `00750de`, `a3e779e`, `46378cb`, `93efae4` e o de alinhamento de evidências. Skips do CI (51) = 23 locais + 1 `test_phase1_acceptance` (corpus, pré-existente) + 21 de corpus (novos) + 6 de evidência retida ausente no runner (`test_assign_decoder` e `test_function_decoder_v14`). A contagem anterior de "23 + 21 + 6" estava errada em 1. Decoder v14, regra congelada e gate `gate-product-v14` inalterados. Pendências com motivo: Windows 10 e assinatura digital dependem de ambiente/decisão do usuário; homologação com usuários depende do usuário; build no CI depende de decisão de custo/artefatos. Evidências em `C:\Users\daniel_trajano\Documents\progress-r-evidence\stage46-product\` (`manifest.tsv` com horários, exit codes e SHA-256 dos logs).
- Etapa 45 (`stage/45-release-0.5.1`, release v0.5.1, Fase 1, sem commit, sem tag, sem release até aprovação do supervisor e autorização do usuário para publicar). **Decisão (2026-12-02): expansão do decoder encerrada por ora.** Motivo: Etapas 43 e 44 não acharam construção isolada que complete procedures em número relevante (curva das 24 procedures do teto: 0 com tamanhos provados; Fase B não executada). Decoder v14 e `gate-product-v14` inalterados nesta release. Próximo foco: **Fase 4 do PRD (produção)** — instalador, documentação, diagnóstico e regressão por versão; condição de avanço: homologação por usuários e ambiente-alvo. Release 0.5.1 = `dev` atual: Etapa 42 (avisos de não validado fora do `.p` e da GUI; classificação mantida no JSON: `behaviour_evidence: none-for-rule`, `result_class`, `procedure_type_provenance`; cabeçalho `Result: PARTIAL NON-COMPILABLE`) + registro das Etapas 43 e 44. Métricas iguais à 0.5.0 (452 procedures + 20 funções; 2420 SAME, 0 DIFF; 252 `same` = 28 observáveis + 224 sem lógica observável).
  - **Onde retomar a expansão (só com holdout novo e prova por compilação controlada):** (a) `0x212f` (atributo de handle; bloqueia 5 procedures de objeto do teto): medir em `.r`/compilação real, não em sintético (o sintético não reproduziu o bloqueio); (b) SYSTEM-DIALOG por cláusula: tamanho 88 é 1 caso real (`dveni01a.r`, `pi-procura-arq`), 64/80 sintéticos; tamanho muda com FILTERS/INITIAL-DIR/UPDATE; (c) FIND com WHERE: 240/288/296 conforme expressão, sem regra; FIND sem WHERE = 224 já provado; (d) FOR EACH: `condition handler layout`, `0x73`/`0x102f` não confirmados; layout não derivado. Também não medidos: `0x75`, `0x202f`, `0x56`, `0x24`, `0x0`, `0x4008`.
  - Evidência: `C:\Users\daniel_trajano\Documents\progress-r-evidence\release-0.5.1\` (manifesto, logs, SHA-256). Histórico: `docs/progresso-historico.md`.
- Etapa 44 (`stage/44-construct-package`, sem commit, sem mudança de produto; **parada A', regra corrigida**): a primeira parada (Fase A) usou regra circular (só aceitava tamanhos já conhecidos). Refeita com tamanhos derivados por compilação controlada OpenEdge 12.2 sem `-db` (temp-table/variáveis; sentinela por linha `+4`, `+8==0`; posição e ordem independentes). Provados (fixo em variantes): FIND sem WHERE = 224 (opcodes 0x41/0x141/0x37/0x137/0x142/0x140 conforme NO-ERROR/kind); CREATE 24 (0x39); DELETE 32 (0x3a); MESSAGE 1 arg 88 (0x9/0x1009); OUTPUT TO 112 (0x6); OUTPUT CLOSE 32 (0x50); PUT 64 (0x51). Não provados: FIND com WHERE (240/288/296), SYSTEM-DIALOG real (88 em 1 caso validado; cláusulas mudam o tamanho), 0x75, 0x202f, 0x212f, 0x56. Curva das 24 procedures do teto com tamanhos provados: **0**; < 10 → Fase B não executada. Bloqueios do teto por grupo (RELATORIO-fase-A-prime §Curva): `0x72` em 3 procedures de tela (`pi-procura-*`); `0x212f` em 5 procedures de objeto (`init-object`, `get-attribute*` etc., `dvwm11a`/`esp_pedidos_wms`); os demais em programas sem tela (`0xe`, `0x41`, `0x1009`, `0x3a`, `0x75`, `0x202f`, `0x56`). Não é majoritariamente GUI: tela e sem tela misturados; FIND sem WHERE aparece em 1 grupo. Tabela, evidência e limites: `C:\Users\daniel_trajano\Documents\progress-r-evidence\stage44-construct-package\RELATORIO-fase-A-prime.md`. Etapa 43 (medição negativa, mesma branch): FIND sozinho = ganho 0; `0x141` = FIND com NO-ERROR; `0x41` = FIND sem NO-ERROR; `0x73`/`0x102f` não confirmados como FOR EACH; FOR EACH (temp-table, compilação controlada) = `condition handler layout`. Evidência e limites em `docs/progresso-historico.md` e `C:\Users\daniel_trajano\Documents\progress-r-evidence\stage43-find-foreach\RELATORIO.md`.
- Etapa 42 (`stage/42-clean-output`, Fase 1, sem commit; decisão do usuário 2026-12-01: seguir sem banco de dados e tirar da saída visível o aviso de não validado). Removido do `.p` o comentário `/* BEHAVIOUR: ... */` (`reconstruction.py`, `_type_provenance_comments`); não há texto de "não validado" na aba Código .p nem em log da GUI/CLI. Mantidos no relatório JSON: `procedure_type_provenance[].behaviour_evidence: none-for-rule`, `result_class`, `type_provenance` e a regra de promoção (`generated_source_validation.py`) inalterados; `TYPE provenance` no `.p` mantido. Cabeçalho do `.p` (`reconstruction.py:273`) sem "unvalidated" (decisão do planner: "partial ABL"); `Result: PARTIAL NON-COMPILABLE` e o aviso documental (`:265-267`, RF-08) mantidos. Resultados, contagens e SHA-256: ver a entrada de Etapa 42 em `docs/progresso-historico.md`.
- Etapa 40 (`stage/40-release-0.5.0`, preparação da release v0.5.0, sem commit, sem tag, sem release até aprovação do supervisor): decoder v14 inalterado (regra congelada SHA-256 `3DA9AF58B96C32417640F4FE5AA7DEEC19ACED0F436C078E309ABD7371CDF695`); registro das Etapas 38 e 39 nesta release. Versão 0.5.0 em `pyproject.toml`, `packaging/installer.iss`, `packaging/build_release.ps1`, `src/progress_decompiler/gui/main_window.py` e READMEs. Gate `gate-product-v14`: 452 procedures e 20 funções decodificadas; 2420 SAME, 0 DIFF; 252 unidades `same` (9 procedures + 19 funções com lógica observável, 146 `pi-trata-state`/`state-changed` no-op, 78 `local-exit` vacuosos). Suíte padrão `Ran 694 tests in 256.506s`, `OK (skipped=23)`; opt-in `Ran 694 tests in 513.749s`, `OK (skipped=1)`; compileall exit 0; build e `--self-test` passaram; smoke de CLI (CP850 estrito, avisos presentes) passou; homologação Windows Sandbox `pass`. Evidências, manifesto e notas em `C:\Users\daniel_trajano\Documents\progress-r-evidence\release-0.5.0\`. Ressalvas: APPLY sem validação comportamental; testado só Windows 11 Sandbox; binários não assinados; `.exe` portátil sem recurso de versão; gate funcional geral não atingido.
- Etapa 39 (medição de pareamento de oráculos, somente medição; sem branch própria, registrada junto com a Etapa 38 e a release 0.5.0; sem mudança de produto, sem `.r` executado, sem compilação OpenEdge, nenhum SAME/DIFF novo). Universo do gate v14 (390 `.r`, split 283/107 por arquivo): 3317 unidades = 2844 + 452 procedures e 1 + 20 funções; decodificadas 472, recusadas 2845. Oráculo por arquivo em `referencias/`: 228 sem candidato, 162 com candidato único, 0 ambíguo. **Decodificadas sem oráculo: 218**: 77 caminho MAIN exato na rede; 81 caminho com prefixo de unidade não montada, remapeável para compartilhamento de rede; 6 basename de índice único com cobertura; 17 basename ambíguo; 10 sem candidato; 6 MAIN exato com cobertura de nomes falha; 5 MAIN inacessível sem remap útil; 1 MAIN exato `no-definition`; 8 diretiva inline no arquivo; 7 nome ausente no fonte. Projeção por correção (decodificadas, 472): C1 caminho MAIN exato +77 (derivação 56, holdout 21); C2 remap de prefixo de unidade para compartilhamento +81; C3 basename único +6; C6 diretiva inline só no corpo +4; C7 include por ordem PROPATH 0; união **+168** decodificadas (125 derivação, 43 holdout), todas sem banco. Observáveis decodificadas: 31 = 28 com oráculo hoje + 3 sem: 2 `calcula-linhas` (`es0001ttrp.r`, `es0002rp.r`; MAIN exato; ganham oráculo com C1) + 1 `FUNCTION limpa-texto` (`dvcr11.r`; MAIN exato com `no-definition`; não ganha com nenhuma correção). Ganho de oráculo observável decodificado = 2 (projeção; SAME não medido). Observáveis recusadas (475; 104 já com oráculo): C1 +10 (6 com banco), C7 +11 (com banco), união **+21** (17 com banco; 4 sem banco: derivação 3, holdout 1). Conclusão: ganho de oráculo observável (projeção) = **2** unidades, SAME não medido; o gargalo é o decoder (primeiro bloqueio das observáveis recusadas) e a dependência de banco (17 de 21), não o pareamento. As projeções por split (derivação e holdout) leram o holdout; nada foi freezado. Próxima regra do decoder exige holdout novo. Correção ao texto da Etapa 38: o rótulo "cabeçalho não reconhecido" (78) não foi confirmado; são 78 sem `PROCEDURE`/`FUNCTION` com o nome no fonte (definição em include, em outro `.p` ou externa). Integridade: 12404 arquivos lidos (compartilhamentos de rede 11734; `referencias/` 654; pasta de evidências 14; outros 2), diferenças size/mtime antes/depois: 0. Limites: oráculo extraído pelo `function_gate.oracle_extraction` sem alteração; remap de prefixo de unidade não verificado (unidade não montada); compilador de include por PROPATH não verificado; cópias divergentes (12) sem decisão; "observável" por assinatura. Evidência: pasta de evidências `stage39-oracle-pairing\` (`RELATORIO.md`, `sha256-stage39.txt`).
- Etapa 38 (`stage/38-observable-behaviour`, investigação, sem commit, sem mudança de produto; decoder v14 e `gate-product-v14` inalterados; **parou após passo 3**, teto de ganho < 10). Definição de unidade **observável**: procedure com parâmetro `OUTPUT`/`INPUT-OUTPUT` (assinatura `PROC`) ou função (retorno), cujo corpo não dependa só de UI/banco. Universo do gate v14: 2845 unidades recusadas (2844 procedures + 1 função); observáveis por assinatura 475 (474 procedures + 1 função; derivação 349, holdout 126 — contagens de holdout lidas nesta etapa antes de qualquer freeze, pois o passo 1 pede contagem por split). Com oráculo de unidade (`referencias/` com fonte única; 228 sem arquivo de oráculo; 143 com arquivo mas sem extração da unidade: 65 = 57 com nome ausente no texto + 8 com diretiva inline no arquivo; 78 sem `PROCEDURE`/`FUNCTION` com o nome no fonte, rótulo "cabeçalho não reconhecido" corrigido na Etapa 39): **104** (derivação 83, holdout 21). Destas, **91 têm FIND/FOR EACH/CREATE/DELETE/RELEASE/etc. no corpo do oráculo** (não validáveis sem banco; excluídas do ranking) e **13 sem banco** (derivação 12, holdout 1; tela 6, sem tela 7). Ranking por primeiro bloqueio (teto correto: o decoder para no primeiro bloqueio, então uma construção só desbloqueia unidades cujo primeiro bloqueio é ela): máximo sem banco = **3** (`0x72`: 3; `0 code base candidates`: 3, incluindo `MostrarPopup` do holdout; ambos sem prova de cadeia completa). Sem banco: `0x3c/1` 2; `0x56`, `0x20/1`, `0x50004`, `NO-UNDO variable table bounds`, `reference outside function frame` 1 cada. Com banco (excluídas): `0 code base candidates` 35, `condition handler layout` 24, `0x141` 15. Como nenhuma construção sem banco chega a 10 unidades (nem o teto total sem banco), **não houve compilação OpenEdge nova, decoder v15, freeze nem gate v15**. Limites: observável é por assinatura (mensagens/`RETURN-VALUE` em corpos recusados não medidos); banco/UI por regex no texto do oráculo, não por decode; cadeia após o primeiro bloqueio não medida (teto). "Etapa 29: 283/107" reconciliado na Etapa 39: são contagens de arquivos `.r` por split (283 derivação, 107 holdout), não de unidades. Evidências em `C:\Users\daniel_trajano\Documents\progress-r-evidence\stage38-observable\`.
- Etapa 37 (`stage/37-batch-programs`, investigação; decoder v13 e gate `gate-product-v13` inalterados nesta parte; **parou após passo 3** pela regra de projeção < 10; ver rodada 0x1016-b (mudança de produto: decoder v14)): classificação tela × sem tela e ranking de bloqueios em programas sem tela. Critério textual no `.r`: **tela** = marcador `C-Win`; **ambíguo** = sem `C-Win` mas com `adm-`/`CHOOSE`; **sem tela** = demais. Gate v13 (390 `.r`): tela 159 (derivação 114 / holdout 45), sem tela 229 (167 / 62), ambíguo 2 (derivação). Corpus `referencias/` tem 445 `.r`; 55 fora do gate v13, não medidos. Procedures no gate: sem tela 1142 (decodificadas 12: 9 / 3); tela 2087 (290); ambíguo 67 (4). Funções sem tela 21 (20 decodificadas). Primeiro bloqueio em sem tela (1130 recusadas): `unsupported statement record 0x141` 253 (176 / 77); `0 code base candidates` 189; `condition handler layout` 162; `0x75` 80; `area count` 34; `ASSIGN target outside function frame` 34; `UNDO initial item overrun` 34; `UNDO initial list terminator` 33; `0x6f` 31; `expr 0x43/0` 28; `reference outside function frame` 28; `0x73` 21; `0x202f` 21; `0x4008` 19. Sonda descartável (fora do produto, só derivação de ganho; pula registro de statement não suportado com tamanho por varredura de cabeçalho): validação do sucessor 86/113 em sem tela e 184/189 em tela. **Procedures completáveis em sem tela: 6 (derivação), 0 (holdout), mesmo liberando todos os statements desconhecidos**; ganho por construção isolada = 0 em sem tela. Após pular `0x141`, o próximo bloqueio é `expr 0x2a/1` em 225 de 253 casos (suspeita de ser operando do próprio registro; não verificado). Rótulo por oráculo: só 40 `.r` com fonte única verificada (232 ambíguos não usados); `0x141` não rotulado. Fora do escopo, registrado: em tela, `0x1016` (`local-exit`) é o único bloqueio de 145 procedures. Próximo passo (não feito, requer decisão): layout do registro `0x141` e sua relação com `0x2a/1` em compilação controlada. Evidências em `C:\Users\daniel_trajano\Documents\progress-r-evidence\stage37-batch-programs\`.
- Etapa 37, rodada 0x1016 (`local-exit`, mesma branch, sem commit, sem mudança de produto): 145 procedures de tela (104 derivação / 41 holdout; 145 arquivos; todas `local-exit`) têm `0x1016` como primeiro bloqueio e são as únicas que a sonda completa ao pular esse registro. Oráculo (só derivação, fontes únicos): `APPLY "CLOSE" TO THIS-PROCEDURE. RETURN.`; todas as fontes candidatas de 101 de 104 arquivos concordam; 3 sem fonte. Layout medido em compilação controlada OpenEdge 12.2 (13 variantes sintéticas, temp isolado): registro de 32 bytes; `+0` = `0x1016`, `+8` = 0, `+16` = 0, `+20` = 5 e `+26` = `0x7D` para THIS-PROCEDURE; `+20` = pool de handle e `+26` = `0x7F` para variável-handle; `+20` = 1 e `+26` = 2 para FRAME estático; `+32` = próximo statement. Nos 145 casos reais o registro tem essa mesma forma. [Correção pela rodada 0x1016-b, abaixo: o evento **está** ligado ao registro por `+12` (ponteiro de pool para o nó de string). A primeira leitura, que dizia "evento fora do registro", estava errada.] Evidências em `stage37-batch-programs\rodada-1016\`.
- Etapa 37, rodada 0x1016-b (decisão do planner, opção b): **vínculo achado e decoder v14 implementado.** `+12` do registro `0x1016` = offset no pool do nó do evento. Nó `0x98` (string TXS: `+16` = offset em TXS, `+20` = comprimento) para literal comum; nó `0x25` inline com `+18 == 0x04` e payload em `+24` para literal com `:U`; nó `0x22` (variável) é recusado. Alvo: `+20 == 5` com flag `+26 == 0x7D` = THIS-PROCEDURE; flag `0x7F` = handle variável. `+28 == 0` obrigatório (APPLY único). Sintéticos: 42 compilações controladas (`synth-1016`, `synth-1016b`), previsão correta em 100% dos casos decodificados; recusas nomeadas (FRAME, duas APPLY, variável global). Derivação: 104/104 `local-exit` decodificados (102 `"CLOSE"`, 2 `"CLOSE":U`; oráculo 101 concordantes, 2 `:U` sem fonte). Regra congelada `expr-37/decode-rule-v14.py`, SHA-256 `3DA9AF58B96C32417640F4FE5AA7DEEC19ACED0F436C078E309ABD7371CDF695` (freeze 12:49 UTC-3; primeiro freeze 12:42 `90C14AF4…` tinha a constante v13 obsoleta, lógica idêntica). Gate `gate-product-v14`: 2420 SAME, 0 DIFF, 0 perdidas; procedures decodificadas 306 → 452 (derivação 222 → 327, holdout 84 → 125; funções 20 → 20). Os 146 novos são todos `local-exit` (145 tela, 1 ambíguo). **78 `SAME` são vacuosos**: sem parâmetros/retorno e sem mensagens (`RV=V0:`), APPLY não é observável pelo harness; 68 sem oráculo. Validação comportamental do APPLY: nenhuma. Testes: `tests/test_function_decoder_v14.py` (inclui rastreabilidade: SHA do congelado = `RULE_SHA256`, e diferença congelado↔produto só na constante); `Ran 694 tests`, `OK (skipped=23)` (padrão, 157.661 s) e `OK (skipped=1)` (opt-in, 374.297 s).
- Etapa 36 (`stage/36-release-0.4.0`, release v0.4.0 publicada: PRs #103/#104, tag `v0.4.0`): versão 0.4.0 em `pyproject.toml`, `packaging/installer.iss`, `packaging/build_release.ps1`, `src/progress_decompiler/gui/main_window.py` e READMEs. Decoder v13 inalterado (regra congelada SHA-256 `0F5C337BA4BE4A63001EC92B650A5DF7587C02F6A7B0EB236C73A8C206E68A29`). Suíte padrão `Ran 689 tests in 134.245s`, `OK (skipped=23)`; opt-in `Ran 689 tests in 353.531s`, `OK (skipped=1)`; compileall exit 0; build e `--self-test` passaram; homologação Windows Sandbox `pass`. Gate corpus `gate-product-v13`: 306 procedures decodificadas; 2342 SAME, 0 DIFF; 174 unidades `same` (146 são `pi-trata-state`/`state-changed`, CASE vazio). Evidências e notas em `C:\Users\daniel_trajano\Documents\progress-r-evidence\release-0.4.0\`. Ressalvas: testado só Windows 11 Sandbox; binários não assinados; `.exe` portátil sem recurso de versão; gate funcional geral não atingido.
- Etapa 35 (`stage/35-main-block-scope`, investigação, sem commit, sem mudança de produto; branch local apagada vazia): escopo do bloco principal (variáveis de módulo e frames estáticos). Medição no gate v13 (primeiro bloqueio): derivação 190 de 2416 procedures, holdout 64 de 877. Derivação: `reference outside function frame` 49, `ASSIGN target outside function frame` 32, `attribute object kind not verified` 109. Holdout: 7, 15 e 42. Layout em compilação sintética OpenEdge 12.2 (temp isolado, 2 variantes, 14 + 4 procedures): frame de módulo = id 0; referência a global = nó `0x22`, aridade 1, tamanho 24, com frame em +16, slot em +18 e dtype em +20; tabela de variáveis de módulo com entradas de 0x18 bytes (`[0]=0x04`, dtype em `[1]`, flags em `[4..5]`, valor inicial em `[6..]`); nomes ficam no TXS em ordem de declaração, fora da entrada. Frame estático `FRAME fx:HANDLE` e `FRAME fy:HANDLE` geram nós 0x9D idênticos; a diferença entre os dois `.r` está em bytes fora do nó sem vínculo comprovado. **H1 rejeitada no corpus real**: `k+442` não é a tabela de módulo (zeros em dvac01a, dvca01a, es0001); heurística de localização valida só 32 de 281 arquivos; TXS real é tabela de símbolos compartilhada, sem correspondência nome↔slot; frame 1 aparece em 14 referências, então não é só frame de módulo. Projeção da sonda (sem validação de comportamento): **0 procedures ganhas**. Próximos bloqueios: objeto estático (109), referência fora do frame (49), ASSIGN fora do frame (31). Próximos passos de pesquisa (nenhum feito): (a) achar o ponteiro para a tabela de módulo com compilações que variem nº de globais, UNDO e include; (b) achar o vínculo tabela→TXS (índice de nome por variável); (c) achar a estrutura de widget que liga o nó 0x9D a `DEFINE FRAME`. **Decisão: o foco muda para programas sem tela** (sem objetos de widget, sem frames estáticos); escopo global de tela fica bloqueado até (a)–(c). Evidência: `stage35-main-block/RELATORIO-stage35.md` (fora do repo). Produto e regra congelada v13 inalterados.
- Etapa 34 (`stage/34-opcode-9d`, Fase 1, sem commit): decoder v13 = v12 + referência de atributo (opcode `0x9D`, aridade 2, 32 bytes) `OBJETO:ATRIBUTO`, somente para objeto `SESSION` (palavra 20, flag `0x7D`) e variável-handle (ponteiro de pool para nó `0x22` tipo 10, flag `0x7F`), e somente para ids de atributo com nome verificado por compilação OpenEdge 12.2 controlada (`SESSION`: DISPLAY-TYPE, TEMP-DIRECTORY, PARAMETER, CPINTERNAL, NUMERIC-DECIMAL-POINT, DATE-FORMAT, BATCH-MODE, DATA-ENTRY-RETURN; handle: SCREEN-VALUE, LABEL, NAME, TYPE, SENSITIVE). Handle-valued (FIRST-CHILD, NEXT-SIBLING, FRAME) continua recusado pela regra v11; WIDTH-CHARS fora da tabela. Recusas agora nomeadas. Regra congelada `stage34-opcode-9d/expr-34/decode-rule-v13.py`, SHA-256 `0F5C337BA4BE4A63001EC92B650A5DF7587C02F6A7B0EB236C73A8C206E68A29`. Contagem: 482 procedures tinham `0x9d` como primeiro bloqueio (derivação 350 aridade 2 + 4 aridade 3; holdout 128). **Procedures decodificadas: 306 → 306 (sem ganho)**; derivação 222 → 222; holdout 84 → 84. Gate corpus `gate-product-v13`: 2342 SAME, 0 DIFF, sem mudança de comportamento (mesmos 174 `same`, 150 `no-oracle`, 2 `dependency-not-decoded`). Após v13, o primeiro bloqueio dos 482 é: `VALID-HANDLE` (opcode `0xC4/1`, 115 derivação + 45 holdout), objeto estático `frame x:handle` (`attribute object kind not verified`, 109 + 42), handle-valued (102 + 41), ponteiro não-handle (23), aridade 3 (4). Próximo passo (não feito): operandos handle para `0xC4/1` exigem evidência própria (relaxamento da regra v11). Limites: ids e nomes vêm de 25+19 procedures sintéticas; rótulos de objeto `SESSION`/handle verificados nas linhas compiladas, não em toda a base; nenhuma procedure nova validada por comportamento.
- Etapa 33 (`stage/33-oracle-extractor`, Fase 1, sem commit): extrator de oráculo do produto (`function_gate.oracle_extraction`, usado por `extract_oracle_procedure` e `extract_oracle_function`) aceita diretivas `&` entre rotinas (ex.: `&ENDIF`, `&SCOPED-DEFINE`) e marcadores de seção do AppBuilder (`&ANALYZE-SUSPEND`/`&ANALYZE-RESUME`) dentro e fora do corpo. Recusa com motivo explícito: `&IF/&ELSE/&ENDIF`, `&SCOPED-DEFINE` ou `&GLOBAL-DEFINE` dentro do corpo; cabeçalho sob `&IF` aberto ou desbalanceado; diretiva inline (`ASSIGN x = &IF ...`, só `dvwm11a`/`dvwm11atta`). Nenhum ramo de `&IF` é escolhido; o pré-processador OpenEdge não foi usado (decisão textual, ver §3). Decoder v12 e regra congelada inalterados. Não-regressão: 1794 pares (arquivo, rotina) com SHA-256 do texto extraído antes/depois: 1722 idênticos, 72 novos (todos `pi-trata-state`), 0 perdidos, 0 alterados. Gate corpus `gate-product-v12-x33` (CLI do produto, sem runner externo): **2342 SAME** (era 902), **0 DIFF**; 144 unidades `no-oracle` → `same` (72 `pi-trata-state`, 72 chamadores `state-changed`; derivação 100, holdout 44). Holdout (split da Etapa 29): 728 SAME (era 288), 0 DIFF. Comparação com o runner s33: 47 de 72 `pi-trata-state` do runner são `same` no gate do produto; as outras 25 têm fonte só em compartilhamento de rede e não existem em `referencias/` (`unmatched`, por política). O produto valida 26 units a mais que o runner. Dos 2342 SAME, 1440 (144 unidades × 10 chamadas) vêm das unidades novas: `pi-trata-state` (CASE vazio, no-op) e seus chamadores `state-changed`; mensagens não são comparadas. Suíte padrão `Ran 674 tests`, `OK (skipped=20)`; opt-in `Ran 674 tests`, `OK (skipped=1)`. Desde a rodada do gate: `&ELSE`/`&ELSEIF` solto antes de cabeçalho (sem `&IF` aberto) passou a recusar como `unbalanced-conditional`; extração não mudou (1722 idênticos, 72 novos, 0 perdidos) e o gate não precisou ser refeito. Limites: 8 `.r` (16 units) são validados contra a cópia em `referencias/`, cujo SHA-256 difere da fonte de rede casada por índice `exato` (`oracle-sha-network-vs-referencias.txt`); pareamento inalterado, risco de proveniência aberto. 136 procedures sem par `.p/.w` em `referencias/`. Evidências: `C:\Users\daniel_trajano\Documents\progress-r-evidence\stage33-oracle-extractor\`.
- Etapa 32 (`stage/32-entry-case`, Fase 1, sem commit): decoder v12 = v11 + ENTRY com 3 argumentos (opcode `0x54/3`, delimitador CHARACTER) + CASE sem WHEN (vazio ou só OTHERWISE; palavra em registro+0x24 == 0, senão recusa). Regra congelada `expr-32/decode-rule-v12.py`, SHA-256 `E0B0C3419300B566EEB4CDE3F138FABF58BD3CFB3ED70F83B874C16742DC23ED`. Evidência comportamental de CASE: só CASE vazio (`pi-trata-state`); CASE com WHEN/OTHERWISE: só cobertura sintética de renderização. Layout derivado de compilação controlada OpenEdge 12.2 em temp (`stage32-entry-case/synth/s32synth.r`, 25 procedures sintéticas). Procedures decodificadas 166 → 306 (derivação 122 → 222; holdout 44 → 84); funções sem mudança. `pi-trata-state` decodificada em 140/140 (derivação 100, holdout 40). Validação com dependência decodificada (runner s33 fora do repo, `stage32-entry-case/s33_runner.py`; lado reconstruído = ABL v12 de `pi-trata-state` e do chamador; lado oráculo = texto do fonte extraído por extrator estrito; nenhum texto injetado nos dois lados): `pi-trata-state` `same-strict-oracle` 72 (derivação 50, holdout 22); chamadores `validated-with-decoded-dependency` 72 (derivação 50, holdout 22); `same` sem mudança (8 / 0); `DIFF` 0; SAME por chamada 1080 / 440. Das 140 `pi-trata-state` decodificadas, 72 têm fonte mapeada (`map-exato`) e foram validadas; 68 (derivação 50, holdout 18) não têm fonte mapeada, ficam sem oráculo e não contam como validadas. Rótulo anterior `validated-with-oracle-dependency` (texto original injetado nos dois lados) descartado: tautológico. Gate corpus `gate-product-v12`: 902 SAME, 0 DIFF, 158 compilações `compiled`. Gate holdout-32 (40 unidades com status alterado): 0 chamadas SAME (oráculo ausente ou recusa), 0 DIFF, 40 compiladas. Novos 20 SAME do gate corpus (v11 → v12, todos em `dver02a.r`): `pi-trata-state` 0 → 10 (de `refused`) e `state-changed` 0 → 10 (de `dependency-not-decoded`), vindos do gate do produto sem injeção. CASE aceito só sem WHEN (vazio ou só OTHERWISE); CASE com WHEN e ponteiro de saída não zero (sintético c15) recusado sem derivação. Follow-up Etapa 33: extrator de oráculo do produto não acha procedure precedida de `&ENDIF` sem terminador (`pi-trata-state` em `dvac01a.w`); no gate do produto ela segue `no-oracle` nas demais unidades. Limites: mensagens não comparadas; `opcode NxNd/N` ainda é o bloqueio dominante (354 derivação). Relatórios: `stage32-entry-case\report-v11-v12.txt`, `stage32-entry-case\s33-report.txt`.
- Etapa 31 (`stage/31-propath-oracles`, Fase 1, somente evidência, sem mudança de produto): validação com fontes-oráculo do arquivo de configuração da aplicação (compartilhamento de rede, somente leitura; sem escrita, sem execução de `.r`, sem conteúdo de código no repo). Decoder e regra congelada inalterados (v11). Índice `.r` → fonte (390 `.r`): 187 exato (caminho de compilação embutido no `.r` + cobertura de nomes); 105 sem caminho embutido; 86 com nomes não cobertos; 12 com caminho não encontrado; 0 ambíguo. Contagem: 138 = procedures novas da Etapa 29 (todas não-SAME: 73 `dependency-not-decoded`, 65 `no-oracle`); 157 = não-SAME no nível procedure no gate v11 = 138 novas + 19 antigas (17 `no-oracle`, 2 `dependency-not-decoded`); as 9 SAME pertencem às 28 antigas. Cruzamento v10/v11: 28 antigas com mesmo comportamento; nenhuma perdida. Resultados (harness, 0 DIFF): `validated-with-oracle-dependency` 72 (derivação 50, holdout 22): `RUN pi-trata-state` substituído pela cópia do oráculo nos dois lados; `same` 11 (derivação 9, holdout 2; inclui 2 `calcula-linhas` validadas diretamente); `dependency-not-decoded` 28; `no-oracle` 55; total 166. `validated-with-oracle-dependency` não é validação completa. Limite de comparação: `SAME` compara valores de retorno e parâmetros, não mensagens; mensagens iguais em 42 chamadas (derivação, 3b) e 538 chamadas SAME sem mensagem nenhum lado. `pi-trata-state` recusada em 140 `.r` por `opcode 0x54/3` (ENTRY com 3 argumentos); sonda descartável em temp: após aceitar ENTRY/3, 140/140 recusam em `CASE first WHEN`. Limites: procedures com `{include}` não expandidas pelo extrator; o extrator de oráculo não suporta CASE (contorno só no runner de validação, fora do repo). Prova de não-escrita nas fontes de rede parcial. Runner e mapas ficam fora do repo.
- Etapa 30 (`stage/30-release-0.3.0`): release v0.3.0 publicada (tag anotada `v0.3.0` em `main`; `gh release` marcada como latest, não prerelease). Supervisor `APROVADO COM RESSALVAS`, com correção B1 (SHA256SUMS da release com 2 binários, índice de evidências renomeado para `evidence-index.txt`) aplicada antes da publicação. Suíte padrão `Ran 642 tests in 148.668s`, `OK (skipped=16)`; opt-in `Ran 642 tests in 405.731s`, `OK (skipped=1)`; build e self-test passaram; homologação Windows Sandbox `pass`. Notas, manifesto e evidências em `C:\Users\daniel_trajano\Documents\progress-r-evidence\release-0.3.0\`. Ressalvas: 138 procedures novas só compiladas (`compilation-validated` = só compilou); HANDLE equivale a WIDGET-HANDLE; holdout-29 sem comparação comportamental; testado só Windows 11 Sandbox build 26100; binários não assinados; exe sem recurso de versão (ProductVersion vazio); gate de descompilação funcional geral não atingido. Nota Etapa 31: a validação com oráculo ampliou parte das 138 procedures novas (72 com dependência do oráculo, 2 validadas diretamente); as demais continuam só compiladas.
- Etapa 29 (`stage/29-code-base`, Fase 1, sem commit): decoder v11 = v10 + tipos
  `HANDLE` (código 10) e `COM-HANDLE` (código 14). Código 10 é **equivalente**, não
  idêntico: HANDLE e WIDGET-HANDLE são byte-idênticos no R-code (compilação controlada
  OpenEdge 12.2), então a reconstrução emite `HANDLE` e marca `status: equivalent` em
  `type_provenance`. Código 14 é único na compilação controlada (`unique-controlled`).
  Demais códigos (7, 8, 11, 13, 34, 39, 40, 41) seguem recusados com motivo nomeando
  o código; parâmetro de tipo desconhecido recusa antes do scan de base
  (`unsupported data type N in parameter M`). Operandos handle em expressões são
  recusados (sem comparação, atributos ou VALID-HANDLE). `INITIAL ?` é o default de
  handle (omitido); valor inicial não-`?` é recusado. Regra congelada
  `expr-29/decode-rule-v11.py`, SHA-256 `42F6CA1E8D875E3909C399DD999F7A70747B2B51EA193A48749A5C59A986CEB2`.
  Procedures decodificadas: 28 → 166 (derivação 24 → 122; holdout 4 → 44). Funções: 20,
  sem mudança. Gate corpus `gate-product-v11`: 882 SAME, 0 DIFF; 156 compilações
  `compiled`. Gate holdout-29 (43 unidades afetadas): 0 SAME, 0 DIFF. **Limite
  principal:** das 138 procedures novas, nenhuma tem comparação comportamental (65
  `no-oracle`, 73 `dependency-not-decoded`); a validação é só de compilação. Reconstrutor
  parcial; não é decompilador geral.
- Etapa 27: release 0.2.0 publicada.
- Etapa 28 (`stage/28-gui-usability`): release 0.2.1 publicada em 2026-11-26; PR #93 `dc38a783`, promoção PR #94 `97489157`, tag anotada `v0.2.1`. Supervisor `APROVADO COM RESSALVAS`; supervisor não reexecutou suíte/build/Sandbox rodada 3. Builder: `Ran 628 tests in 163.273s`; `OK (skipped=10)`. Compileall, diff-check, build 0.2.1, self-test e Sandbox passaram. CLI `C:\`: exit 2 esperado por falta de permissão, diagnóstico claro, nenhum arquivo; CLI temp exit 0. Produto permanece inspetor estrutural/reconstrutor parcial, não decompilador geral. Evidências e hashes em `C:\Users\daniel_trajano\Documents\progress-r-evidence\release-0.2.1\`.

- Etapa 26 (`stage/26-phase1-gate`): revisão RF-01..08/RF-16 e MVP §11; suíte 613 testes OK (10 skipped), incluindo prova `matador.r` em dois processos/seed hashes. Build PyInstaller/Inno Setup, self-test e homologação Sandbox passaram. **Gate Fase 1 atendido — auditoria supervisor: APROVADO COM RESSALVAS (2026-11-13).** Ressalvas: Sandbox Windows 11 somente, sem Win10/CI limpa; binários não assinados; cancelamento entre fases; codepage pode ser desconhecido; teste pula sem corpus; imports PyInstaller ausentes são opcionais, sem cobertura comprovada de todos caminhos. Promoção `main` liberada conforme gate auditado. Gate geral de descompilação funcional continua NÃO atingido; produto = inspetor/reconstrutor parcial.

- Etapa 25: decoder v10 adiciona `RUN` interno restrito, builtin `RETURN-VALUE`
  e procedures sem áreas. Regra congelada SHA-256
  `8B2C605BEB9ED35A5868B34F334136EAC8B6F0F70B83B8D18B26B974182B3421`.
  Igualdade opt-in: três conjuntos v10 + holdout-25 e corpus passaram; corpus
  decodifica 28 procedures (25 anteriores + `dvcs04:main`, `dvcs04at:main`,
  `es00121:pi-excel-estilo`). Estas 3 têm `RUN` para procedures não reconstruídas,
  registradas como dependências ausentes e não validadas. Gate corpus: 882 SAME,
  0 DIFF. Holdout-25: 352 SAME, 0 DIFF; 10 recusas, quatro conservadoras em
  blocos destino UNDO dentro de procedure NO-UNDO. R2g usa `lower()` e exige RUN
  raiz=descritor. R3 verifica tipos efetivos inferidos em operadores lógicos,
  comparações e aritmética coberta. R4 exige raiz CHARACTER e payload CHARACTER
  em nomes constantes de `RUN`, forma validada e limites do pool. Preflight:
  278 nós de nome avaliados em corpus, holdout-25 e `expr-25*`; 274 constantes
  `(raiz=1,payload=1)`, 4 expressões não constantes já recusadas; zero divergência
  entre nós associados a procedures decodificadas. Gate R4 vs R2g/R3: zero mudança
  de status/motivo; corpus 882 SAME/0 DIFF, holdout 352 SAME/0 DIFF. Em
  constantes/referências, aceita igualdade de tipo ou par
  externo/interno `(5,4)` somente; preflight: 840 arquivos, 1007 constantes/16
  divergências e 1358 referências/4 divergências, todas no par permitido. Strings
  CHARACTER; calls iguais ao retorno da assinatura. Desvio intencional v10, apenas
  mais recusas. Nomes RUN internos não reconstruídos aceitos estruturalmente e
  listados em `missing_dependencies`; comportamento não validado. Ver §3 e
  histórico; Fase 1 aberta, sem promoção.
- Etapa 24: decoder v9 acrescenta procedures internas com/sem `NO-UNDO`, áreas
  UNDO/NO-UNDO e `INITIAL` de parâmetros/locais (`INTEGER`, `CHARACTER`,
  `LOGICAL`, `?`) nas duas áreas; aceita procedure sem parâmetro. Holdout-24:
  86 SAME, 0 DIFF; 7 recusas corretas, incluindo 1 conservadora (`h_mix`),
  0 aceitações indevidas. Corpus: 882 SAME, 0 DIFF; 25 procedures decodificadas.
  v8 em `main` descartava `INITIAL` de parâmetro (repro `expr-24e/pi_out`/`pi_chr`);
  corrigido na v9. Release v0.1.1 corresponde à v7 e não contém procedures.
- Etapa 23: decoder v8 acrescentou procedures internas `NO-UNDO`; falsa tradução
  de `INITIAL` de parâmetro corrigida na Etapa 24. Holdout-23 e corpus originais,
  hashes e limites registrados em `docs/progresso-historico.md`.
- Etapa 22: retirada de v0.1.0 e preparação de pré-release v0.1.1 com decoder
  v7 eram decisão do dono; remoção/publicação cabem ao planner.
- Etapa 21: decoder v7 corrige falsa tradução em IF THEN DO sem ELSE com três
  ou mais comandos, presente na v5 da release v0.1.0 e na v6 anterior em dev.
  `dvcs05b`/`dvcs05c:fnNatExcluida` foram afetadas. Corpus: 578 SAME, 0 DIFF; holdout-22:
  309 SAME, 0 DIFF, sete recusas e nenhuma aceitação indevida. Escopo §3;
  detalhes e hashes no histórico.
- Etapa 20: decoder v6 cobre FORWARD, ASSIGN múltiplo inline e builtins
  adicionais (§3), nos casos testados. Corpus: 19 funções com oráculo,
  418/418 chamadas SAME, 0 DIFF; uma função decodificada sem oráculo não foi
  validada e uma foi recusada por FIND. Holdout-21: 301/301 SAME, seis recusas
  corretas e nenhuma aceitação indevida. Detalhes e hashes no histórico.
- Etapa 18: decoder v5 corrige risco de falsa tradução da v3 em `dev`: slots
  pertencem a frames, de modo que uma global podia ser confundida com parâmetro.
  O risco não se materializou nas oito funções v3 do corpus, que não usavam
  globais e passaram 106/106 chamadas. A v5 verifica frames e tipos de alvos,
  recupera INITIAL e fluxo estruturado restrito (§3). Corpus: 16 funções
  decodificadas, 397 SAME e 0 DIFF; holdout-20/20b: 232 SAME, 0 DIFF e sete
  recusas corretas. Evidências e limites em `docs/progresso-historico.md`.
- Etapas 13–21: decoder de FUNCTION para OpenEdge 12.2, perfil normal, com
  geração `.p` CP850 e comparação comportamental limitada em pares do
  corpus. Gate do PRD para descompilação funcional atingido somente no
  subconjunto testado; produto continua reconstrutor parcial. Evidências,
  holdouts, ressalvas e hashes em `docs/progresso-historico.md`.
- Etapa 17: decoder v3 acrescenta DATE/DECIMAL/CAPS/UPPER/LC/LENGTH/INDEX/
  INTEGER/STRING/REPLACE, chamadas entre funções e ASSIGN múltiplo, sob
  restrições. `expr-17` 90/90, `expr-17b` 42/42; holdout-18 39/39, com 4
  idênticos, 3 equivalentes (nomes/ordem; CAPS≡UPPER), 6 recusas corretas e
  zero falsas aceitações. Equivalência da Etapa 16 não foi pré-registrada.
  Corpus: 8 decodificadas/13 recusadas; gates e hashes no histórico. Limites
  comportamentais e construções recusadas permanecem explícitos; não generalizar.
- Etapa 13b: ferramentas de pesquisa mapeiam cobertura byte a byte e decodificam
  uma tabela candidata de cabeçalho sem admitir novos segmentos. Não foram
  identificados limites de corpos de funções nem executado holdout de regra de
  corpo; detalhes e limitações em `docs/progresso-historico.md`.
- Etapa 12: triagem lexical dos 170 pares identificou 1.847 blocos e 237 sem
  indicadores segundo a regra conservadora; todos os 237 têm mapeamento
  `unresolved`. Top 5 são corpos vazios, sem construções identificadas. Não há
  limites de corpo comprovados nem alvo funcional aprovado. Fonte-oráculo usado
  exclusivamente para seleção; detalhes em `docs/progresso-historico.md`.
- Etapa 11: assinaturas de cabeçalho dos três compiladores locais passaram em
  holdout sintético. Os 445 `.r` correspondem à assinatura 12.2; isso não prova
  autoria e não separa normal de MIN-SIZE. O decoder ASSIGN aceitou zero. A seleção
  de programa inteiro está bloqueada por indicadores lexicais de banco/include;
  triagem de dependências é conservadora, não prova dependência real. Detalhes em
  `docs/progresso-historico.md`, entrada de 2026-11-11.
- Produto atual: inspetor estrutural, recuperação documental em `.p` CP850 e
  reconstrutor parcial das famílias controladas ASSIGN e FUNCTION.
- Descompilação funcional **geral** não demonstrada. Existe reconstrução funcional
  restrita a uma família controlada (`ASSIGN variável = literal.`, ver
  `docs/progresso-historico.md`, entrada "stage/4-min-reconstruction — D: reconstrução
  mínima"): decodificada só do `.r` e recompilada byte a byte nos ranges verificados;
  e ao subconjunto FUNCTION descrito em §3.
  O produto segue inspetor/reconstrutor parcial.
- Integração: `dev` (merge mais recente: PR #67, `stage/8-openedge-validation`).
  `main` pode ser promovida após gate Fase 1 auditado; auditoria 2026-11-13 aprovada com ressalvas, ver estado atual acima.
- Fase 0 foi fechada após probe nativo sem Evidence retornada; Fase 1 adiciona
  saída documental sem abrir o gate de opcode.
- O corpus expandido e seus gates estruturais permanecem preservados.
- PRs recentes integrados: #50 a #66.
- Baseline reverificado na Etapa 5 (T01), sem mudança de código: `Ran 362 tests` /
  `OK (skipped=1)` em duas execuções independentes; `compileall` e `git diff --check`
  com exit 0. Log bruto retido fora do repo, SHA256
  `94BFDF58AF1BA852F514403AA80F4C95B47E6DC36F4F418964912D0CEA7A783E`.
- Etapa 6
  (T03..T07, T06b) entregou: fim de linha do `.p` configurável (`AppConfig.line_ending`,
  `crlf`/`lf`, default `crlf`), propagado a CLI/serviço/relatório/self-test/GUI; relatório
  JSON declarando `reconstruction.output_encoding`/`line_ending` e
  `reconstruction.source_hint` (`unknown`/`w-referenced`, com proveniência e aviso no `.p`
  quando referência a `.w`); e espelhamento da subárvore de entrada no modo recursivo (CLI
  e GUI). Detalhes por tarefa, arquivo:linha e limites em `docs/progresso-historico.md`,
  entrada "stage/6-output-fidelity — Etapa 6: fidelidade de saída (T03–T07, T06b)".
- Histórico datado por etapa, consolidado: `docs/progresso-historico.md`.
- Suíte mais recente (reexecutada nesta sessão, sem mudança de código fora de doc/`.gitignore`):
  `Ran 394 tests` / `OK (skipped=1)`; `python -m compileall -q src tests packaging` e
  `git diff --check` com exit 0.
- Etapa 6 encerrada (T01..T07, T06b, T02): fidelidade de saída e higiene documental.
  O espelhamento de subárvore também vale pela GUI (`gui/main_window.py:186,213,231`,
  `gui/input_model.py:22,80-94,121-123`, `gui/workers.py:29,38,52`,
  `inspection_service.py:244-283`), provado por `tests/test_workers.py:45-99` em Qt
  offscreen — não exercitado em GUI real.
- Etapa 7, T08: a reconstrução da
  família `ASSIGN variável = literal.` passou a sair pelo caminho normal do produto
  (relatório + `.p` de CLI/serviço/GUI), com ponto de decisão único em
  `report.py:89-106` (`assign_family_decode`). Aceito gera `.p` `family-validated` com
  cabeçalho `FAMILY-VALIDATED`, `profile`, `statement_count` e `assumptions`
  (`reconstruction.py:109-155`); recusado mantém `.p` documental
  `partial-non-compilable` e declara o `reason` literal do decoder em WARNINGS e em
  `reconstruction.functional_reconstruction` (`reconstruction.py:280-292`). Provado por
  `tests/test_reconstruction.py:321-404` (1 aceito + 2 recusas distintas, uma delas
  `referencias/matador.r`) e `tests/test_inspection_service.py:276-306` (mesmo report no
  serviço/GUI). Suíte: `Ran 399 tests` / `OK (skipped=1)`, `compileall` e
  `git diff --check` com exit 0.
- Limite declarado do T08: não existe `.r` versionado dessa família, então o caso aceito
  usa bytes sintéticos construídos das regras congeladas (`tests/assign_fixture.py`,
  mesma fixture do `test_assign_decoder.py`), com a busca interna de segmentos do
  decoder trocada por stub — a decisão aceito/recusado não é mockada. Nenhuma
  compilação OpenEdge foi reexecutada nesta tarefa.
- Proveniência por statement serializada no JSON: `assign_family_decode` aceito traz
  `statements` (com `literal_provenance` e `target_provenance`: offset, length, rule,
  confidence), `variable_provenance` e `provenance`/`name_source` por procedure, copiados
  do `DecodedProgram` por `asdict` sem recálculo (`report.py:89-121`), e o mesmo bloco é
  repetido em `reconstruction.provenance`; recusado não cria nenhum desses campos. Provado
  por `tests/test_report.py:56-127` (offsets dentro do tamanho do arquivo, comparação com
  `decode_assign_literals` direto, `write_json_report` ao final). Suíte: `Ran 401 tests` /
  `OK (skipped=1)`, `compileall` e `git diff --check` com exit 0.
- Limite declarado do T09: a proveniência só foi conferida contra a fixture sintética da
  família (`tests/assign_fixture.py`), não contra um `.r` real — nenhum existe versionado.
- Recusa fora da família agora é auditável: o `else` de `report.py:119-127` serializa
  `assign_family_decode.checks` com os mesmos pares que `DecodeResult._unknown` recebeu
  (só `set` vira lista ordenada; nenhuma chave inventada), mantendo `status: unknown` e o
  `reason` literal do decoder; o ramo aceito não cria o campo. Provado por
  `tests/test_report.py:128-207` com 3 recusas de `_unknown` distintas —
  `referencias/matador.r` (`assign_decoder.py:156`), cauda truncada
  (`assign_decoder.py:159`) e nome de variável fora da família (`assign_decoder.py:203`) —
  cada uma com `reason` diferente, `result_class` `partial-non-compilable`,
  `functional_reconstruction` `{"status": "refused", ...}`, `.p` sem `ASSIGN `/
  `FAMILY-VALIDATED` e `write_json_report` sem `TypeError`. Suíte: `Ran 403 tests` /
  `OK (skipped=1)`, `compileall` e `git diff --check` com exit 0.
- Limite declarado do T10: só 3 dos 19 pontos de recusa do decoder estão cobertos por
  teste; o texto das mensagens de `_unknown` não foi revisado.
- Etapa 8, T11:
  `generated_source_validation.validate_generated_source(p_path, config, *, compiler=None)`
  compila uma CÓPIA do `.p` em `tempfile.TemporaryDirectory` próprio
  (`generated_source_validation.py:29-49`), reusando `openedge._compile_one`,
  `controlled_driver_source("normal")` e `_compile_identity` sem alterar `openedge.py`.
  Sem config retorna `skipped`; `OpenEdgeConfigurationError` vira
  `{"status": "configuration_error", "reason": ...}` sem propagar. O retorno traz
  `status`, `return_code`, `stdout`/`stderr`, `compiler_status` quando houver,
  `source_sha256` e `compile_identity` (com `compiler_path`/`compiler_sha256`,
  `openedge.py:228-229`); `r_code` é descartado. Provado por
  `tests/test_generated_source_validation.py` (6 casos: skip, erro de config, mensagem
  idêntica ao validador, cópia isolada + original com sha256 intacto + temp removido,
  erro do compilador sem sucesso fabricado, nenhum `.r` passado ao compilador).
  Suíte: `Ran 409 tests` / `OK (skipped=1)`, `compileall` e `git diff --check` exit 0.
- Limites declarados do T11: nunca exercitado contra OpenEdge real (compilador sempre
  injetado em teste). Nome `generated_source_validation` escolhido por já existir
  `validation.py` com outro propósito.
- Etapa 8, T12: `generated_source_validation.promote_result_class(report, validation)`
  (`generated_source_validation.py:54-102`) devolve um relatório NOVO (`copy.deepcopy`) e só
  grava `reconstruction.result_class = "compilation-validated"` quando TODAS valem:
  `validation["status"] == "compiled"`, `return_code == 0`, `compile_identity` com
  `compiler_path`+`compiler_sha256`, `source_sha256` presente e igual a
  `sha256(report["reconstructed_abl"].encode(reconstruction["output_encoding"]))`
  (chave gravada em `report.py:129`). `functional_reconstruction.status == "refused"` nunca
  é promovido, mesmo com compilador OK. Sem promoção, a classe anterior fica byte a byte e
  `reconstruction.compilation` recebe a evidência copiada do validador mais um `reason`
  legível; nenhum campo de sucesso é inventado. Provado por
  `tests/test_generated_source_validation.py:133-226` (promoção completa, não-mutação de
  entrada, 4 status não-compilados, identidade incompleta, sha256 divergente, recusa).
  Suíte: `Ran 415 tests` / `OK (skipped=1)`, `compileall` e `git diff --check` exit 0.
 - Limites declarados do T12: o `result_class` do topo do relatório (`report.py:72`, sempre
  `metadata`) não é tocado; até aquele T12 nenhum compilador OpenEdge real havia sido
  executado nesse marco. O vínculo por sha256 compara o texto
  em memória, não os bytes do `.p` em disco: se o gravador aplicar fim de linha diferente do
  texto do relatório, a promoção é negada (falha conservadora, nunca falso positivo).
- T13: correção coberta por 3 testes; suíte `Ran 423 tests` / `OK (skipped=1)`;
  `python -m compileall -q src tests packaging` e `git diff --check` com exit 0.
  Limites: `result_class` do topo permanece
  `metadata`; nenhum OpenEdge real foi executado. Detalhes no histórico.
- Etapa 9 integrada em `dev` (PR #68): CLI aceita `--line-ending`; GUI persiste fim de linha, executável, DLC e WRKDIR,
  e envia configuração OpenEdge ao serviço somente com o trio completo. Testes Qt offscreen
  e compilador simulado; nenhum OpenEdge real executado. Suíte: `Ran 427 tests in 99.042s` /
  `OK (skipped=1)`; detalhes em `docs/progresso-historico.md`.
- Etapa 10: compilação real promoveu 15 gates controlados; a recusa do gate normal
  `gate-n1-single` (`unknown`) era esperada pelo plano, que prevê `identical` no
  perfil `min-size`. Os 12 controles e `referencias/matador.r` foram recusados.
  Detalhes e hashes no histórico. Validação restrita à família `ASSIGN variável =
  literal.` em artefatos do experimento controlado com OpenEdge 12.2. Naquele marco,
  o gate do PRD ainda não havia sido atingido; ver atualização das Etapas 13–16 acima.
- Limites/lacunas vivas: opcode, IR, limites de instrução e `.p` funcional geral continuam
  bloqueados; cobertura completa dos segmentos textuais de um perfil
  OpenEdge 12.2 e recuperação de comandos/expressões/fluxo ainda não provadas.

## 2. Concluído

### Inspeção e corpus

- [x] Indexação recursiva de referencias/, incluindo .r, .p e .w.
- [x] Pareamento por caminho relativo/nome-base e manifest explícito com hashes.
- [x] Registro de ambiguidades, órfãos e cobertura.
- [x] Leitura binária limitada, SHA-256, hexdump, strings e offsets.
- [x] Extração estrutural dos 12 nomes de procedures de matador.r.
- [x] Extração de 19 registros de parâmetros de matador.r.
- [x] Relatórios preservam regras, confiança, limitações e campos desconhecidos.
- [x] Proteção contra geração de relatórios dentro do corpus.
- [x] Detector conservador: ausência de perfil comprovado retorna unknown.
- [x] Inventário recursivo do corpus expandido preserva SHA-256, pareamentos por
      nome relativo, órfãos e grupos ambíguos.
- [x] Auditoria de layout registra tabelas fixed admitidas e mantém candidatos
      múltiplos como diagnóstico, sem promover ranges ambíguos.
- [x] Testes de corpus aceitam cardinalidade variável e mantêm o gate estrutural
      de `matador.r`.

### Corpus expandido observado em 2026-11-03

- 618 arquivos indexados: 445 `.r`, 90 `.p`, 83 `.w`.
- 170 pares por nome relativo; 0 grupos ambíguos; 278 arquivos órfãos.
- 1.426 nomes confirmados, 1.241 procedures com assinatura e 991 parâmetros.
- 445 tabelas fixed admitidas: 422 `fixed_segment_header_v1`, 13
  `fixed_segment_header_after_record_padding_v1` e 10
  `fixed_segment_header_after_ext_records_v1`.
- Todos os 445 R-code têm ranges estruturais observados; regra post-`EXT` exige
  candidato único strict após último registro `EXT` e diretório validado;
  ambiguidade não admite.
- 14 arquivos contêm marcador estrutural `EXT`; 10 usam a regra post-`EXT`, sem
  diagnóstico de parser.
- Hash-pinned report fora do repositório:
  `C:\Users\DANIEL~1\Documents\progress-r-evidence\corpus-stage0-20261103-v6.json`;
  SHA-256 `d7230031e2124a1bc2230c87f272bddf19ab4ef719db61a55fb6553bba64b7b5`.
- Pares pequenos com procedure confirmada e sem mismatch: `dvir02`,
  `cad-grupo-molde`, `cad-fator-conv` e `rel-item-codbarra`.

### Aplicativo desktop

- [x] PySide6: arquivos, pastas, arrastar/soltar e fila.
- [x] Inspeção em lote, progresso, logs e resultados independentes.
- [x] Cancelamento entre etapas e política de conflitos.
- [x] Abas Metadados, Hexdump, Símbolos, Código .p, Evidências,
      Diferenças e Erros.
- [x] Configuração persistente em %APPDATA%\ProgressRInspector\config.json.
- [x] Saída padrão C:\; inspeção operacional independe do corpus.
- [x] Escritor CP850 estrito testado, sem substituição silenciosa.
- [x] Teste de lote com 20 entradas preservando originais.

### Empacotamento

- [x] Spec PyInstaller, instalador Inno Setup e script de release.
- [x] Verificação da lista permitida de arquivos empacotados.
- [x] Executável e instalador gerados em validação anterior.
- [x] Smoke test do executável no Windows atual.
- [ ] Instalação/desinstalação e execução em Windows limpo.

### Pesquisa binária

- [x] Compilação isolada de fontes sintéticas CP850.
- [x] Repetições, máscaras de volatilidade e diferenciais com âncoras.
- [x] Separação entre derivação e holdout.
- [x] Candidato de armazenamento literal validado em holdout histórico.
- [x] Candidatos de referências a literal/alvo validados em 20 previsões
      de holdout; significado permanece limitado ao perfil estudado.
- [x] Retenção de .r e sidecars com caminhos, tamanhos e hashes.
- [x] Parsers estruturais fixed_segment_header_v1 e
      compact_min_size_segment_header_v1.
- [x] Admissão compacta endurecida: marcador, diretório completo,
      IDs únicos, limites e rejeição de sobreposição.
- [x] Cinco testes negativos acrescentados na última entrega.
- [x] Diretório compacto agora materializa somente as entradas declaradas
      por `directory_count`; entradas válidas após o diretório são ignoradas.
- [x] Matriz mais recente: 280/280 observações aceitas;
      140 normal e 140 MIN-SIZE; dois attempts falhos recuperados.
- [x] Evidência segmentar observada nos 280 outputs.
- [x] Revalidação durável reproduzível sem recompilar: relatório, R-code,
      sidecars e ranges conferidos por SHA-256.
- [x] Analyzer de battery segmentar com retenção opcional e caminho de artefato
      validado por teste de hash.
- [x] API `procedure_code_link_v1` para associação estrutural de `PROC` records
      a ranges de código admitidos, com estados `candidate`, `ambiguous` e
      `unresolved` e proveniência dos campos do range.
- [x] Relatórios JSON incluem `procedure_code_links` sem promover anchors a
      corpos de procedures.
- [x] Auditoria CLI `--audit-retained-procedure-links` verifica artefatos retidos
      por hash e grava links/ranges/proveniência por slot.
- [x] Battery v4 com 11 construções, 44/44 compilações e 44/44 artefatos
      retidos; análise completa em 4 pares por construção.
- [x] Controle fixo `FixedExperimentControl` prependido para deslocar cada
      construção-alvo para uma segunda procedure.
- [x] Matriz count discriminante separou derivação/holdout e perfis normal/
      MIN-SIZE: 15 experimentos por perfil, 120/120 compilações e artefatos
      retidos.
- [x] Matriz count alinhada removeu confounds de nome, stem e comentário;
      8/8 compilações e artefatos retidos. Como roots e `PROPATH` diferiram,
      não isola causalidade da contagem.
- [x] Matriz count×path controlada: 4 células, 8/8 compilações e artefatos
       retidos; mesma fonte usa mesmo caminho dentro de cada root, enquanto os
       roots diferem. Comparações estáveis observaram efeitos de count e path.
- [x] Matriz ASSIGN same-source-path com derivação e holdout disjunto: normal e
      `MIN-SIZE`, 5 repeats × 2 batches, `160/160` observações aceitas por fase;
      source path e `PROPATH` iguais por par, hashes de fonte distintos e CWDs
      de processo isolados/registrados.

## 3. Provas restritas e o que ainda NÃO está provado

- [x] Etapa 37 rodada 0x1016-b (decoder v14, `APPLY`): no subconjunto testado, `APPLY <evento> TO THIS-PROCEDURE` e `TO <handle-variável>` (registro `0x1016`, evento de nó `0x98`/`0x25`), com recusas nomeadas. Provado: layout do registro e do nó do evento em 42 compilações OpenEdge 12.2 controladas (previsão 100% nos decodificados) e 104/104 derivação com oráculo consistente onde há fonte. NÃO provado: comportamento do APPLY (efeito de UI; os 78 `SAME` são vacuosos), multi-APPLY, eventos variáveis globais, atributo `:U` fora dos casos observados, holdout comportamental.
- [ ] Etapa 33 (extrator de oráculo): a extração é textual. Só a máscara de busca ignora as linhas `&`; o texto entregue ao harness mantém essas linhas intactas. Sem pré-processador OpenEdge. Motivo: o pré-processador exigiria `COMPILE ... PREPROCESS` do fonte completo, com `{include}` e PROPATH de rede fora do repo, e ainda não decidiria `&IF` dentro do corpo sem escolher ramo; não foi executado (avaliação por leitura). Consequência: oráculo só é aceito quando o texto não depende de ramo. Validação do produto usa somente `referencias/`; 8 `.r` com fonte de rede de hash diferente e 25 oráculos só em rede ficam fora da validação do produto.
- [ ] Etapa 29 (v11): HANDLE/WIDGET-HANDLE não são distinguíveis no R-code; render
      `HANDLE` é equivalência, não identidade (justificativa: compilação controlada
      OpenEdge 12.2, `hctrl.r`). Limite de produto: a palavra-chave original
      (`HANDLE` ou `WIDGET-HANDLE`) não é recuperável do `.r`; o `.p` traz aviso
      `TYPE provenance` e o relatório `procedure_type_provenance`. PRD §13 risco 2.
      Vetores de gate para handle são só `?`; nenhum handle válido é gerado.
      Procedures handle decodificadas não têm comparação comportamental (ver §1).
      Operações sobre handles (atributos, métodos, VALID-HANDLE, comparação) seguem
      recusadas por motivo de opcode.
- [x] No subconjunto testado de OpenEdge 12.2 normal: limites e formato dos
      registros de instrução, decoder por perfil, representação intermediária
      mínima, emissão `.p` a partir do `.r` e recompilação com comportamento
      comparado em corpus independente (`dvbb01`, `dvcs05b`, `dvcs05c`,
      `dvpd01t`). O gate do PRD é atingido para esse subconjunto, não para o
      programa inteiro: FUNCTION com RETURN, IF [ELSE], ASSIGN e expressões
      `+ - * /`, comparações, AND, OR, NOT, TRIM e SUBSTRING, com constantes
      INTEGER, CHARACTER, LOGICAL e `?`, sujeitos às restrições do decoder.
      A v5 também cobre, nos casos testados, IF/ELSE com DO, DO simples,
      DO TO/BY, DO WHILE, LEAVE/NEXT com rótulos, MODULO, locais com INITIAL
      e checagem de frame. A evidência não estende a prova a todas as combinações.
      A v6 acrescenta FORWARD, ASSIGN múltiplo em qualquer posição, ASC, CHR,
      LEFT-TRIM, RIGHT-TRIM, ABSOLUTE, DECIMAL, NUM-ENTRIES, ENTRY, LOOKUP,
      FILL, R-INDEX, ROUND, TRUNCATE, MONTH, DAY, YEAR, WEEKDAY, TRIM com dois
      argumentos, BEGINS, MATCHES e menos unário, nas aridades testadas.
      A v7 acrescenta CASE com WHEN/OR/OTHERWISE, ramos DO e aninhamento, além
      de REPEAT, REPEAT WHILE e REPEAT TO com handlers padrão, nos casos testados.
      Isso não é prova exaustiva de cada combinação ou de cada opcode.
- [x] Etapa 24, nos casos testados: procedures internas com/sem `NO-UNDO`, áreas
      UNDO/NO-UNDO, parâmetros e locais com `INITIAL` (`INTEGER`, `CHARACTER`,
      `LOGICAL`, `?`) e procedure sem parâmetro. Holdout-24: 86 SAME/0 DIFF,
      7 recusas (inclui 1 conservadora `h_mix`), 0 aceitações indevidas. Recusados:
      globais, `RUN`, `EXTENT`, `INITIAL DATE/DECIMAL` em área UNDO e função com
      local UNDO. Corpus: 882 SAME/0 DIFF; 25 procedures decodificadas;
      `es0001rp:calcula-linhas` validada; 17 `no_oracle` (15 anteriores + dois
       sem fonte). v8 em `main` descartava INITIAL de parâmetro; release v0.1.1
       usa v7 e não contém procedures. Falsa tradução v8 não ocorreu na release.
       Isso não prova recuperação geral de procedures. Hashes e limites no histórico.
- [x] Etapa 25, nos casos testados: `RUN` para procedure interna por nome
       constante, assinatura e argumentos `INPUT`/`OUTPUT`/`INPUT-OUTPUT` compatíveis;
       `RETURN-VALUE` como builtin sem argumentos; procedure sem área de variáveis.
       `RUN` externo, dinâmico/VALUE, handle e NO-ERROR, conversões e formatos não
       suportados continuam recusados. Corpus: 882 SAME/0 DIFF; 28 procedures
       decodificadas; três novas com dependências RUN ausentes, não validadas.
        Holdout-25: 352 SAME/0 DIFF; 10 recusas, quatro conservadoras em STORE de
        destino. Evidências, hashes e limites em `docs/progresso-historico.md`.
         R3 verifica tipos efetivos de operadores sob regra v10 congelada; R4
         exige raiz CHARACTER (1), payload CHARACTER (1), forma de constante e
         limites do pool para nome RUN. Preflight: 278 avaliações, 274 pares (1,1),
         4 nós não constantes já recusados; 0 divergências entre decodificados.
         R4 vs R2g/R3: zero mudanças de status/motivo. Hardening R1 exige tipo de resultado do nó raiz igual ao tipo do descritor
        em cada argumento RUN; regra congelada v10 não continha essa checagem.
        Scanner prévio nos conjuntos de igualdade/corpus encontrou 0 incompatibilidades.
- [ ] Identidade e limites gerais de corpos de funções e seus descritores;
      a tabela candidata não é admitida como mapa geral de ranges.
- [ ] Limites e formato gerais de instruções, e opcode/operandos de ASSIGN
      fora das famílias controladas.
- [ ] Candidato segmentar de `REPEAT loop` em `directory:1`; ainda sem
      identificação de opcode, limite ou operandos.
- [ ] `EXTENT`, `RUN` externo/dinâmico, globais,
      `INITIAL DATE/DECIMAL` em área UNDO e função com
      local UNDO permanecem recusados no decoder de procedures. A recuperação geral
       RUN interno para procedure não reconstruída pode ser aceito estruturalmente;
       dependência aparece em `missing_dependencies`, sem validação comportamental.
       Recuperação geral de corpos de procedures não está provada. `INITIAL` em `NO-UNDO` para DATE/
      DECIMAL não integra a prova. Falsa tradução v8 de INITIAL de parâmetro em
      `main` foi corrigida na v9; release v0.1.1 (v7) não inclui procedures.
- [ ] Decoder geral por perfil, AST/IR geral e reconstrução de fluxo completo.
- [ ] Recuperação geral de procedures, bloco principal e banco; FOR EACH/REPEAT FOR,
      REPEAT/DO com ON ERROR/ENDKEY/STOP explícitos, TRANSACTION, bloco DO em
      linha única, código inalcançável, globais/shared, variável sem NO-UNDO, EXTENT, ENTRY/LOOKUP ou
      NUM-ENTRIES com delimitador, LOGICAL(), FUNCTION … IN SUPER, STRING com
      formato, OUTPUT em FUNCTION, MESSAGE/DISPLAY, SUBSTRING de dois argumentos e MIN-SIZE
      permanecem fora do subconjunto aceito. Uma função recusada no corpus v7
      permanece não recuperada.

Etapa 17 (decoder v3) comprova somente os casos comportamentais cobertos para
DATE/DECIMAL/CAPS/UPPER/LC/LENGTH/INDEX/INTEGER/STRING/REPLACE, chamadas entre
funções e ASSIGN múltiplo. Testes de limites e recusas não autorizam generalização;
ver hashes, resultados e ressalvas em `docs/progresso-historico.md`.

O resultado legado `inconclusive; opcode: not_identified` refere-se à pesquisa
geral anterior, não invalida o subconjunto FUNCTION acima. Fase 0 encerrada como
`inspector/partial reconstructor`; o gate geral de decoder continua bloqueado.
Etapa 2 (2026-11-09): regra de layout para N `ASSIGN var = literal` seguidos
(pilha de frames de 32 bytes, literal int32) validada em holdout nos dois perfis
(rodada 3), com ressalvas registradas, e o alvo (variável) de cada statement
localizado e validado em holdout (etapa B). Essa observação histórica isolada
não constituía decoder nem geração `.p` naquele momento.

Subgate legado de shape: aberto para `REPEAT loop` no perfil OpenEdge 12.2.
Validação v2 estrita inicial: fechada por divergência de âncora; holdout v8
corrigido reabriu subgate de shape.
Gate geral de decoder/IR: ainda bloqueado fora dos subconjuntos comprovados.

280/280 mede completude do experimento, não percentual de código recuperado.
Holdout de armazenamento/referências não equivale a holdout de opcode.

## 4. Pendências imediatas de confiabilidade

- Expansão do decoder encerrada por ora (decisão Etapa 45, 2026-12-02). Não criar decoder v15 nem freeze sem o critério de retomada do §1 (Etapa 45). Pendências de produto ficam na Fase 4 do PRD (§6 / `PRD.md` §12).
- R2 (Etapa 48) — diferença do exe do CI × local: **atribuída e reduzida na Etapa 49** (ver §1). Causa: DLLs OpenSSL 3.5.9 (`libcrypto-3-x64.dll`, `libssl-3-x64.dll`) do PATH do runner, coletadas pelo hook PySide6 QtNetwork; Python 3.13.17 × 3.13.3 (OpenSSL 3.0.16 e VCRUNTIME diferentes). Corrigido no CI (PATH filtrado no build; Python 3.13.3). Resíduo final 118 928 bytes (exe CI, run `47096126333`, 46 113 222 B × local 45 994 294 B; 0,26%): `ucrtbase.dll` e `api-ms-win-*` no TOC; origem (SO do runner) é hipótese não provada; não corrigido. Python do CI fixado em 3.13.3 por paridade com o build local: subir o patch do Python do CI exige subir o do build local junto, com nova evidência de build. Não usar artefato do CI como release: release sai só do build local auditado (`build_release.ps1`), com hashes registrados.
- R4 (Etapa 48) — **fechada na Etapa 49**: actions pinadas por SHA de commit (`checkout`, `setup-python`, `upload-artifact`, ver §1); `packaging/build-requirements.txt` e `packaging/test-requirements.txt` com hashes sha256 e `pip install --require-hashes`. Limite: `pip install --no-deps .` (job tests) ainda usa build isolation do próprio projeto (setuptools sem hash). Runner `windows-2025` segue sem versão de imagem fixada (versão registrada em cada log).
- APPLY (`0x1016`, decoder v14, pós-Etapa 37): limites declarados. (1) Sem validação comportamental: APPLY é efeito de UI; os 78 `SAME` são vacuosos (`RV=V0:`, sem mensagens), a classe é compilação/sintaxe, não comportamento. (2) Multi-APPLY (`+28 != 0`, ex.: duas APPLY na mesma procedure) continua recusado: o segundo campo de ligação não foi decodificado. (3) Evento variável (nó `0x22`) recusado: variável de módulo (global) cai em "reference outside function frame". (4) `:U` vem do nó `0x25` (`+18 == 0x04`), verificado em 6 compilações e em 2 procedures reais sem oráculo; a forma geral do atributo não foi provada. (5) Alvo FRAME estático recusado. (6) Holdout: 41 procedures decodificadas, 22 `SAME` vacuosos e 19 sem oráculo, sem nenhuma comparação de efeito. (7) `+12` é ponteiro de pool para o nó do evento (verificado nos sintéticos e em 102 dos 104 reais da derivação; nos 2 restantes é nó `0x25`, também lido); valores reais como `0x3c08` são offsets de pool. A linha do statement fica em `+4`.
- Programas sem tela (pós-Etapa 37): a sonda não encontrou construção de statement que, isolada, complete procedures em número relevante (máximo 0 para `0x141`; 6 procedures completáveis se todos os statements desconhecidos fossem liberados). Próximo gargalo em sem tela: `0 code base candidates` (189), `condition handler layout` (162) e `expr 0x2a/1` (chegada após `0x141`). Antes de implementar decoder v14, exigir evidência do layout de `0x141` e da relação com `0x2a/1`; ganho esperado de qualquer construção isolada é < 10 procedures.
- Validação comportamental (pós-Etapa 38): dos 475 unidades observáveis recusadas, só 104 têm oráculo e só 13 não dependem de banco; teto de ganho sem banco = 3 unidades por construção (ver §1, Etapa 38). Nenhuma construção sem banco justifica decoder v15 agora. Para crescer a validação observável, antes é preciso (a) resolver pareamento de oráculo (Etapa 39: correções C1 e C7 somam +21 observáveis, 17 com banco; C2 e C3 não ganham nenhuma observável) ou (b) validar banco com base de dados de teste (fora do escopo atual). Nenhum `SAME` novo nesta etapa; os 78 `SAME` vacuosos da v14 não contam como validação comportamental.
- Pareamento de oráculo (Etapa 39, medição): 218 decodificadas sem oráculo; holdout lido nas Etapas 38 e 39 (próxima regra do decoder exige holdout novo). Antes de qualquer regra de caminho, exigir prova por compilação do candidato em temp isolado (estrutura do R-code igual ao `.r`), SHA-256 do fonte e, para include, compilação com include resolvido. Ordem recomendada: C1 (caminho MAIN exato, com as 12 cópias divergentes resolvidas antes), C6 (guard de `&` inline em todo o corpo), C2 (remap de prefixo de unidade, só com prova), C3, C7 (adiado: todas com banco). Não implementado nesta release.
- Escopo global (pós-Etapa 35): não implementar escopo de bloco principal antes de achar (a) ponteiro da tabela de variáveis de módulo, (b) vínculo tabela→TXS, (c) estrutura de widget para o nó 0x9D estático. Critério de aceite quando retomar: cada referência global resolvida com nome e tipo verificados em 100% das ocorrências da derivação; holdout só após freeze; `DEFINE VARIABLE` dos globais usados entra na saída `.p`. Pesquisa de programas sem tela tem prioridade (decisão da Etapa 35).
- Decoder (pós-Etapa 34, rodada 2): rascunho v14 (`VALID-HANDLE` 0xC4/1, comparação handle `= ?`/`<> ?`, atributo handle-valued, sistema 0x9F) tem layout verificado por compilação controlada (`stage34-opcode-9d/synth-v14/`), mas **0 procedures ganhas na derivação** (pré-freeze, só derivação). Rascunho fora do produto (`stage34-opcode-9d/draft-v14-not-frozen/`); produto mantém v13 congelado. Bloqueios seguintes nas mesmas procedures: referências a widgets/frames estáticos (`reference outside function frame`, `attribute object kind not verified`; nome do objeto não recuperável com evidência: `FRAME fx` e `FRAME fy` produzem o mesmo nó 0x9D, e os bytes que diferem entre os dois compilados não têm vínculo comprovado com o nó) e statements não suportados (`unsupported statement record`). Próximo passo exige evidência de vínculo nome↔referência estática, ou suporte a statements.

Antes de ampliar afirmações sobre os segmentos:

- [x] Consumir diretório compacto pela contagem efetivamente validada.
      O caminho compacto materializa exatamente `directory_count` entradas;
      o scanner legado continua separado para tabelas fixed normais.
- [x] Garantir que ranges admitidos venham somente das entradas validadas
      também no caminho legado de tabelas fixed normais.
      IDs duplicados, ranges sobrepostos e ranges sobre texto/debug/init/tabela
      não entram em `segments`.
- [x] Verificar conflito entre candidato direto e candidatos encontrados
      por varredura; tabela explícita do cabeçalho vence, enquanto múltiplas
      candidatas compactas de fallback permanecem ambíguas.
- [x] Testar sobreposição da própria tabela/diretório com ranges fixos.
- [x] Registrar offsets dos campos binários que sustentam cada range.
      `source_field_offsets` preserva offsets dos campos `id/offset/size`;
      ranges fixed preservam os campos `offset/size` da tabela.
- [x] Auditar fixtures com payload menor que slice; nenhum caso existente
      encolhia `bytearray`, e `_write_exact` protege novos payloads.
- [x] Ajustar testes de ID duplicado/sobreposição para terem layout válido
      nos demais aspectos e falharem somente pela condição pretendida.
- [x] Testar contagens-limite, truncamento físico e entradas excedentes.
      Cobertos `0`, `64`, `65`, diretório truncado, payload no EOF,
      payload além do EOF e diretório além da janela de varredura legada.
- [x] Documentar campos ainda desconhecidos no cabeçalho normal;
      o `u32` em `table_offset + 28` não é tratado como `directory_count`.
- [x] Restringir marcador `EXT` a início de registro ou separador NUL;
      registros consecutivos contam separadamente e texto embutido não conta.
- [x] Exigir diretório compacto ou legado validado nos fallbacks post-`EXT`;
      count zero, truncamento e candidato sem entrada não são admitidos.

Contagem compacta, limites, truncamentos, proveniência, scanner fixed legado,
política de candidatos, fallback post-`EXT` e documentação de campos
desconhecidos concluídos nesta sessão.

## 5. Plano histórico de prova de ASSIGN

Registro histórico das etapas de pesquisa; não representa o estado atual do
subconjunto FUNCTION (ver §1 e §3).

### A. Reanálise dos artefatos retidos

- [x] Conferir hashes antes de usar os arquivos.
- [x] Reanalisar sem recompilar a mesma matriz desnecessariamente.
- [x] Separar diferenças por segmento e perfil de compilação.
- [x] Identificar candidatos afetados por controles de fonte e procedures.
- [x] Registrar candidatos, descartes, cobertura e perguntas restantes.
- [x] Verificar contagens esperadas/recebidas de cada comparação.

Aceite: relatório reproduzível sem promover metadados a instruções.

### B. Experimento discriminante

- [x] Pergunta inicial: o shape de `REPEAT` sobrevive a controles e holdout
      disjunto sem depender de procedure fixa ou comentário.
- [x] Manter contexto/declarações fixos com `FixedExperimentControl`.
- [x] Variar presença e multiplicidade; manter controles de comentário/nome e
      duas repetições por lado.
- [x] Preservar controles de metadados e repetições.
- [x] Congelar hipótese de localização, bytes e âncora antes do holdout.
- [x] Executar matriz count com derivação/holdout disjuntos, `REPEAT`/`DO`/
      `ASSIGN`, contrastes sequencial/nested e controles de fonte.
- [x] Repetir `REPEAT` com nome, stem e comentário idênticos entre fases;
      diferença de span persistiu. A matriz não controlava path/`PROPATH`, então
      o resultado não separava layout por contagem de layout por caminho.
- [ ] Provar hipótese de posição, largura, opcode e operandos.
- [x] Tratar normal e MIN-SIZE como perfis explícitos.
      Bytes iguais entre perfis não são requisito universal;
      interpretação semântica de cada regra precisa comprovação.

Aceite: hipótese que explique os controles sem confundir pools/metadados.

### C. Corroboração nativa, quando necessária

- [x] Usar REA para análise binária específica; alvo admitido, probes estreitos
      expiraram com `MCP error -32001: Request timed out`.
- [x] Reutilizar evidência existente; evitar buscas já esgotadas.
- [ ] Buscar vínculo entre região candidata e leitor/intérprete.
- [x] Registrar identidade do alvo, operações, timeout, cobertura ausente e
      limitação em `docs/phase-0-closeout.md`.

Histórico:
- _progres.exe: buscas REA anteriores sofreram timeout.
- Ghidra local forneceu observações estáticas limitadas.
- 0x00c539d0 é slot IAT de strncpy, não tabela de dispatch R-code.
- Caminho 0x00a130f0 contém dispatch de registros candidato;
  não foi confirmado como intérprete R-code.
- prodbg.dll foi identificado como ponte debugger/PVM candidata,
  não fonte comprovada de opcodes.

Resultado desta etapa: target `_progres.exe` admitido por SHA-256; instruction,
procedure e assembly probes em `0x00a1333b`/`0x00a130f0` expiraram. Nenhuma
Evidence nativa nova. Timeout não é evidência negativa sobre semântica.

### D. Regra congelada e holdout independente

- [x] Congelar regra e hash antes de compilar novos holdouts.
- [x] Usar casos disjuntos da derivação.
- [x] Exigir localização única e shape exato.
- [x] Incluir rejeição de entradas inválidas na admissão e paths duplicados.
- [x] Revisar hipótese após holdout alinhado, reservar nova prova independente:
      span local não é identidade; próxima prova usa campos/ranges estruturais.

Aceite: opcode/operandos comprovados, não apenas correlação de armazenamento.

### E. Reconstrução mínima

Somente após D:
- [ ] Decoder do perfil comprovado, com rejeição de desconhecidos.
- [ ] IR mínima para ASSIGN com proveniência.
- [ ] Gerador .p CP850, validando bytes e caracteres.
- [ ] Recompilação isolada via OpenEdge configurado.
- [ ] Validação comportamental sintética com autorização explícita.
- [ ] Relatório com classe real de saída.

Aceite: primeiro .r → .p funcional, sem consultar fonte-oráculo na geração.

## 6. Restante do PRD

Fechamento (Etapa 50): status por requisito, critério e fase em `docs/relatorio-final.md` (§3 a §5; versão en em `docs/final-report.md`). Os itens abaixo continuam abertos, exceto os marcados `[x]`; a classe do produto segue sendo inspetor com reconstrutor parcial.

- [ ] Perfis comprovados de família/versão e codepage de entrada: parcial;
  versão por assinatura de cabeçalho comprovada em holdout sintético, codepage
  de entrada e autoria não comprovadas.
- [ ] Pareamento por metadados R-code verificáveis.
- [ ] Interpretação comprovada de códigos numéricos de assinaturas.
- [ ] Declarações, variáveis, tipos, expressões e escopos.
- [ ] IF/THEN/ELSE, DO, FOR EACH, RUN e demais construções.
- [ ] Procedures complexas, parâmetros e chamadas.
- [ ] Tabelas, buffers, queries e dependências de banco/includes/PROPATH.
- [ ] Reconstrução de elementos GUI quando viável.
- [ ] Validação contra pares independentes do corpus: parcial, seis funções em
  quatro pares e vetores limitados; restante não validado.
- [ ] Integração da reconstrução e compilação opcional no desktop: parcialmente atendida;
  GUI verificada apenas offscreen e compilação apenas com simulador.
- [ ] Visualização avançada e navegação de offsets.
- [ ] Cancelamento de operações longas dentro de uma etapa.
- [ ] Regressões por versão e ampliação somente com amostras suficientes.
- [ ] Validação de empacotamento em ambiente limpo/CI: parcial. Sandbox Windows 11 do instalador `pass` (Etapas 46 e 47); CI roda testes e build de artefatos internos (Etapas 48 e 49; não são release); recurso de versão do `.exe` concluído (Etapa 46). Windows 10 não testado.
- [ ] Homologação de instalação e uso em Windows-alvo.
- [ ] Documentação operacional, diagnóstico e limitações finais: parcial. Guia de uso pt-BR/en entregue (Etapa 46, com limites); diagnóstico (relatório depurado para suporte) pendente.
- [x] Registrar blocker nativo e fechamento honesto da Fase 0.

Fases:
0: evidência estrutural avançada; semântica ainda em investigação.
1: atendida com ressalvas (Etapa 26: gate auditado como APROVADO COM RESSALVAS em 2026-11-13; homologação Sandbox Windows 11 `pass`). Pendências do usuário: Windows 10 e assinatura digital (`docs/relatorio-final.md` §9). Ressalvas: codepage de entrada pode ser desconhecida; cancelamento só entre fases.
2: reconstrução funcional restrita às famílias comprovadas; ampliação bloqueada
   pela prova de instruções/operandos fora delas.
3: ampliação encerrada por decisão da Etapa 45 (ganho zero sucessivo, Etapas 34–44); retomada só com holdout novo e prova (§1, Etapa 45).
4: produção parcial: guia de uso, versão do `.exe`, CI de testes e build (Etapas 46–49), instalador homologado em Sandbox Windows 11 (Etapa 47); homologação com usuários, Windows 10 e assinatura digital pendentes, dependendo de ação do usuário (`docs/relatorio-final.md` §9).

### 2026-11-03 — stage/0-phase0-closeout — probe nativo bloqueado

- Target `_progres.exe` aberto somente leitura; PE x86; SHA-256
  `96c98a49120c7b9c943f754f88f5e60353f088c5a9d977147d58bd5c324e7277`.
- `rea_inspect_native_instruction(0x00a1333b)`,
  `rea_procedure_info(0x00a130f0)` e
  `rea_procedure_assembly(0x00a130f0)` retornaram
  `MCP error -32001: Request timed out`.
- Nenhum Evidence nativo novo. Timeout classificado como limitação de provider;
  não como ausência de leitor, opcode ou intérprete.
- Fase 0 encerrada como `inspector/partial reconstructor`; decoder, IR e `.p`
  funcional continuam bloqueados.
- Relatório: `docs/phase-0-closeout.md`.
- Baseline: `217/217` testes; compileall e `git diff --check` passaram após edição.

## 7. Evidências e referências

Leia:
- PRD.md
- AGENTS.md
- docs/phase-0-verification.md
- docs/phase-1-verification.md
- docs/format-observations.md
- docs/opcode-proof-investigation.md

Relatório segmentar ASSIGN mais recente:
C:\Users\DANIEL~1\AppData\Local\Temp\opencode\assign-instruction-segmented-20261102-v4-report.json

SHA-256:
ffc58a8e6fa5f989f1cd46660271c43ee65f1a6821ae595e3b905a5041271a31

Artefatos:
C:\Users\DANIEL~1\AppData\Local\Temp\opencode\assign-instruction-segmented-20261102-v4

Cópia durável fora do Git:
C:\Users\DANIEL~1\Documents\progress-r-evidence\assign-instruction-segmented-20261102-v4
C:\Users\DANIEL~1\Documents\progress-r-evidence\assign-instruction-segmented-20261102-v4-report.json

Battery opcode v4:
C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-battery-v4-report.json
C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-battery-v4-analysis.json

SHA-256 battery report:
d42acf31003531e4224cb843cf1dd3e8039c1d34957d6a78a69b3cc3271f4111

SHA-256 battery analysis:
af673975b86104eec627b189111c1c27404bb7e2be63c879b57f2caed4518485

Holdout de shape opcode v1:
C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-holdout-v1-report.json
C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-holdout-v1-analysis.json
C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-holdout-v1-validation.json

SHA-256 holdout report:
0b48dda2cb0fd620787b81fb28cfc0815d574117769b9bbd013f6533cdce2f65

SHA-256 holdout analysis:
fa248abe03f874d0226d01089c13cce8e809cca9d9a795a93adec25b02163763

SHA-256 holdout validation:
fd130cb82084ce60bb46fe6be11c2a2a7a02a7f096a0423abc1ae3d455486a6d

Holdout de shape opcode v2, com validação endurecida:
C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-battery-v4-analysis-v2.json
C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-holdout-v1-analysis-v2.json
C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-candidate-freeze-v2.json
C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-holdout-v2-validation.json

SHA-256 derivation analysis v2:
af673975b86104eec627b189111c1c27404bb7e2be63c879b57f2caed4518485

SHA-256 holdout analysis v2:
fa248abe03f874d0226d01089c13cce8e809cca9d9a795a93adec25b02163763

SHA-256 candidate freeze v2:
ee80939f09c82a1d0bacda6aeb7de03f5f22429b830272a029d5bda507716083

SHA-256 holdout validation v2:
5cec458a2b8e90b4d53b1db318cb10f3f887359c2895d7fba6a744d234f8b689

Resultado v2 estrito inicial: `status=inconclusive`, `candidate_gate=closed`,
`decoder_gate=blocked`. Holdout antigo usava nome de arquivo diferente e
divergia em `anchor.after_hex` (`14` versus `11`).

Holdout de shape opcode v8 corrigido:
C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-holdout-v8-report.json
C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-holdout-v8-analysis.json
C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-holdout-v8-validation.json

SHA-256 holdout report v8:
9224895530503e13e43f0213158f7b2dd39891aa76a2a87c9b739526ec1f400e

SHA-256 holdout analysis v8:
c46fa3f7883ce90a81d5ef68e5ac01d4bd48ebdee6f150ebbdf0e51da1ec5721

SHA-256 holdout validation v8:
4db624f502d19eaac0a5455d38ff6ba80b49c491dfdddcadbd756096b2adcc98

Resultado v8: `status=pass`, `candidate_gate=open`, `decoder_gate=blocked`,
`errors=[]`. Holdout mantém mesmo source stem, nome de procedure e prefixo;
fontes continuam disjuntas por variação de keyword case após corpo-alvo.

Holdout orientado a limites v1:
C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-boundary-holdout-v1-report.json
C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-boundary-holdout-v1-analysis.json

SHA-256 boundary report:
551f9d44c7d57d4b59d571cd3c3ff3fe863fc512aa53de16ff87476d4750f76d

SHA-256 boundary analysis:
e44e621a34be32a73fbbdb72962e1f226e4e1d056707166f650537bd98418369

Holdout orientado a limites v2:
C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-boundary-holdout-v2-report.json
C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-boundary-holdout-v2-analysis.json

SHA-256 boundary v2 report:
8811c1ae2fc84815097af44d7750508a4916eb7666f7a0700da87ca874837325

SHA-256 boundary v2 analysis:
e630a42a3b112eaa5ced9f359bd88db5ea3aea220fcd288959d52c432da935e2

Holdout orientado a limites v4, rerun em root novo:
C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-boundary-holdout-v4-report.json
C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-boundary-holdout-v4-analysis.json

SHA-256 boundary v4 report:
c5dc8b7d8cef8a4b285080d66be567e9568470eb8904b4371a287c9e0e12eebe

SHA-256 boundary v4 analysis:
34dc57468e4d929b94cc45fdb7b16f7711ac46f788d3ff256a1abc4b1265f120

Boundary v4: 6 experimentos, 24/24 compilados e 24/24 retidos. Reproduziu
`03 -> 04` no span `69..70` e `04 -> 05` no span `77..78`, ambos em
`directory:1`. Controle de nome continuou gerando candidato confounded;
controle de corpo e opcao de cabecalho nao geraram candidato `directory:1`.
Resultado continua exploratorio: sem nova regra, `decoder_gate=blocked`.

Boundary v5 corrigiu o controle de nome para larguras iguais (`Alpha` versus
`Bravo`):
C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-boundary-holdout-v5-report.json
C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-boundary-holdout-v5-analysis.json

SHA-256 boundary v5 report:
daca77372cecf227965227711761bdd688d31ab7593bf0067ae7219263612674

SHA-256 boundary v5 analysis:
f462af9e3f51795ccd000b40ffd051e79e53777a5337fbe95cb4a61859831401

V5 repetiu os dois deltas de contagem e ainda mostrou candidato `directory:1`
no controle de nome, alem de delta em `directory:43`. Conteudo do nome, nao
somente largura, altera bytes compilados; controle de nome continua apenas
diagnostico. Nenhuma regra nova foi congelada.

Matriz count discriminante, roots independentes:

- Derivação normal:
  C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-derivation-normal-v1-report.json
  C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-derivation-normal-v1-analysis.json
  report `c7ef3ac55328d2db015c7f834b0a0490e1ce22dbde2e56e9c56de7d3af794c48`
  analysis `ea73a34c0a43cc070883e535ba5440bd433237977c0963e6731fa27856b23ce7`
- Holdout normal:
  C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-holdout-normal-v1-report.json
  C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-holdout-normal-v1-analysis.json
  report `b3a04261ec0210169c83f79f291f1ad47f76b8e3c35325789947b77a063d2a2f`
  analysis `4e8745f6d18bf59b8b3611598927ae5be016d52164b34911a14101ea62afa64f`
- Derivação MIN-SIZE:
  C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-derivation-min-size-v1-report.json
  C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-derivation-min-size-v1-analysis.json
  report `55c7296eb9b02084fe704d8811bc0abfe1902f4b19a226a2e9c1328d7a30fe32`
  analysis `0bc64334999f5c89ca332601ce46acd8601dc9fec769d68acdffc127c9d98839`
- Holdout MIN-SIZE:
  C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-holdout-min-size-v1-report.json
  C:\Users\DANIEL~1\Documents\progress-r-evidence\opcode-count-holdout-min-size-v1-analysis.json
  report `c097183d95eebe73c314731234ee545776585322cebd7b6abe627a492ec43284`
  analysis `f298916a994af47cad8ed18023fe8f5de9c1ab1737608a62550568993ab83d7d`

Resultado: normal repetiu `02 -> 03 -> 04 -> 05` em `directory:1` na derivação;
holdout mudou span. MIN-SIZE não reteve candidato action-code no holdout.
Perfil/layout dependente; sem boundary/opcode/operando provado. Sem regra nova.

Revalidação ASSIGN segmentar, sem recompilar:

- Relatório: `C:\Users\DANIEL~1\Documents\progress-r-evidence\assign-instruction-segmented-20261102-v4-report.json`.
- Revalidação: `C:\Users\DANIEL~1\Documents\progress-r-evidence\assign-instruction-segmented-20261102-v4-revalidation-v3.json`.
- SHA-256 revalidação: `f1743274b7d7091af9f5f3e783ae66837a38e89b6c12343cd5b61610c6401adc`.
- 280/280 R-code, 1.120/1.120 sidecars, 280 mapas segmentares observados,
  zero erro; deltas armazenados coincidiram.
- Hipótese: `inconclusive`; eixos suportados `procedure` e `operand`.
  Candidatos: 2 em `directory:43`, 2 em `fixed:text`, 3 uncovered;
  zero em `directory:1` action code.
- Mapeamento agora valida todas as 10 inventories por caso; divergência de
  range vira `ambiguous`, nunca usa somente o primeiro repeat. Validator exige
  repeats `{1,2}`, labels por célula e cwd de subprocesso distinto; novos runs
  registram o cwd efetivo `attempt-*`.
- Holdout operand existente: 20/20 previsões coincidentes, perfil e hashes
  de fontes conferidos; somente referências candidatas, sem opcode.

Auditoria bilateral de proveniência ASSIGN, sem recompilar:
- Revalidação: `C:\Users\DANIEL~1\Documents\progress-r-evidence\assign-instruction-segmented-20261102-v4-revalidation-v9.json`.
- SHA-256: `42ef13fe94feb90982445625636f9ab7404283110f32fdcba7b1270a81e0ac78`.
- Cada campo candidato agora resolve `left` e `right` separadamente, por âncora,
  gap, repeat e range estrutural próprio; deslocamento entre repeats não vira
  identidade de range.
- Valida spans canônicos, spans observados, bounds/EOF, cardinalidade de âncora,
  cobertura de range e identidade através de todas as observações. Falha em um
  lado não promove o campo.
- Contrato declarado agora valida todos os slots esperados, rejeita duplicatas e
  não admite observações com identidade, sidecar ou range inválidos.
- Resultado real: `complete=true`, zero erros; `280/280` R-code verificados e
  admitidos, `1.120/1.120` sidecars, `280` mapas segmentares; quatro campos
  cobertos nos dois lados (`2 directory:43`, `2 fixed:text`), três `uncovered`,
  zero `directory:1`; hipótese continua `inconclusive`.
- Checagem limitada dos 20 artefatos normais: em `assign_instruction_one_alpha`,
  offsets `1391/1511` são `70/00`; em `assign_instruction_one_beta`, `00/70`.
  Ambos permanecem dentro de `directory:43` (`alpha [1232,1664)`, `beta
  [1232,1552)`). Observação de bytes/ranges apenas; não identifica opcode.
- Testes: `190/190`; `compileall`; `git diff --check`; sem decoder, IR ou `.p`.

- [x] Preservar evidência temporária em armazenamento local durável.
      Revalidação: 280 R-code, 1.120 sidecars, 1.260 ranges com proveniência,
      zero erro e zero divergência estrutural.

OpenEdge previamente configurado:
- Executável: C:\Progress\DLC122\bin\_progres.exe
- DLC: C:\Progress\DLC122
- WRKDIR: C:\OpenEdge\WRK122
- SHA-256 do executável estudado:
  96c98a49120c7b9c943f754f88f5e60353f088c5a9d977147d58bd5c324e7277

## 8. Arquivos principais

- src/progress_decompiler/segments.py: segmentos e ranges.
- src/progress_decompiler/openedge.py: experimentos e retenção.
- src/progress_decompiler/retained_evidence.py: revalidação de artefatos.
- src/progress_decompiler/opcode_battery.py: análise segmentar da battery.
- src/progress_decompiler/stability.py: estabilidade e diferenciais.
- src/progress_decompiler/samples.py: casos controlados.
- src/progress_decompiler/assign_instruction_hypothesis.py: gate de frame.
- src/progress_decompiler/assign_operand_hypothesis.py: referências candidatas.
- src/progress_decompiler/encoding.py: escrita CP850.
- tests/test_segments.py e tests/test_openedge.py: regressões pertinentes.
- PROGRESSO.md: estado, gates, evidências e protocolo de continuidade.
- .vscode/launch.json: F5 de testes e desktop.
- packaging/build_release.ps1: construção de release.

## 9. Protocolo de continuidade

1. Ler AGENTS.md; deste documento só §1, §3 e §4 (grep de títulos + offset/limit); PRD.md por seção.
2. Conferir git status; preservar alterações existentes.
3. Escolher primeiro item pendente da seção 4.
4. Criar branch stage/<etapa>-<slug> (etapa = plano de §1) a partir de dev.
5. Implementar somente fatia coerente e sua cobertura automatizada.
6. Executar testes pertinentes; suíte completa para integração.
7. Atualizar este documento: alterações, comandos, resultados e lacunas.
8. Commit/push/PR/merge somente quando explicitamente solicitados.
9. Não marcar conclusão com base em intenção ou resumo anterior.
10. Ao bloquear, registrar hipótese, evidência e próximo experimento.

PowerShell — suíte equivalente ao F5 Phase 1:
```powershell
$env:PYTHONPATH = "src"
$env:QT_QPA_PLATFORM = "offscreen"
python -m unittest discover -s tests -p "test_*.py" -v
```

Verificações:
```powershell
python -m compileall -q src tests packaging
git diff --check
```

Regras permanentes:
- referencias/ somente leitura.
- .r como dados não confiáveis; nunca executar automaticamente.
- Fontes .p/.w e sidecars são oráculos, não entrada escondida do gerador.
- Entrada tem codificação própria; saída reconstruída obrigatoriamente CP850.
- Toda reconstrução exige offsets, regra/parser e confiança.
- Resultado desconhecido permanece desconhecido.
- Sem promessa de prazo ou percentual funcional sem evidência.

## 10. Registro das próximas sessões

Histórico completo (2026-11-02 a 2026-11-09) em docs/progresso-historico.md. Para cada nova entrega, acrescentar lá, e manter o estado atual só em §1:
- Data e branch:
- Objetivo:
- Arquivos alterados:
- Evidências e hashes:
- Testes executados/resultados:
- Commit/PR, se autorizado:
- Limitações:
- Próxima ação:
