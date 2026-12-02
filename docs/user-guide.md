# User guide — Progress R Inspector

Practical guide for version 0.5.1 (Windows). The program reads OpenEdge/Progress compiled `.r` files (R-code) as data and writes a JSON report and a documentary `.p`. It never executes `.r` files, does not read databases, and does not generate general compilable code. See [Limits](#8-limits).

Portuguese version: [guia-de-uso.md](guia-de-uso.md).

## 1. Install

- Use `progress-r-inspector-setup.exe`. The installation is **per user** (no administrator rights) and goes to `%LOCALAPPDATA%\Programs\Progress R Inspector`.
- The installer and the `.exe` are **not digitally signed**. Windows SmartScreen may show "Windows protected your PC". Confirm the file origin (compare the hash published with the release) and choose "More info" → "Run anyway" only if you trust the source.
- The installer can launch the program at the end. Shortcuts are created in the Start menu and on the desktop.
- Python is not required: the executable is self-contained.

## 2. First run

- The window has an input queue, a settings block, action buttons and seven detail tabs.
- User settings are stored in `%APPDATA%\ProgressRInspector\config.json`. They are kept when you uninstall.

## 3. Add `.r` files

- **Adicionar .r** (Add .r): choose one or more `.r` files. Other extensions are rejected.
- **Adicionar pasta** (Add folder): scans a folder. Tick **Recursão → Incluir subpastas** (Recursion → Include subfolders) before adding if you want subfolders.
- **Remover** (Remove) removes the selection; **Limpar** (Clear) empties the queue.

## 4. Output folder

- Field **Saída** (Output), default `C:\`. Generated files are `<name>.relatorio.json` and `<name>.p`.
- Why `C:\` can fail: writing to the root of the drive normally requires administrator rights. Without permission the program shows "Sem permissão para gravar em ... — escolha outra pasta de saída" (no permission to write to ... — choose another output folder) and writes nothing.
- Pick a folder you own, for example `%USERPROFILE%\Documents\progress-r-output`, with **Procurar…** (Browse…). The folder does not need to exist: the program creates it and tests writing before starting.
- **Conflitos** (Conflicts):
  - *Recusar sobrescrita* (Refuse overwrite), the default: if `<name>.p` or `<name>.relatorio.json` already exists, the item is refused and nothing is deleted.
  - *Adicionar sufixo* (Add suffix): writes `<name>.1.p` and `<name>.1.relatorio.json` without overwriting.
- **Quebra de linha do .p gerado** (Line break of generated .p): *Windows (CRLF)* (default) or *Unix/Linux (LF)*.

## 5. Progress path, executable and WRKDIR (optional)

Without them the program only inspects and writes the documentary `.p`. OpenEdge compile validation runs only when all three fields are filled in:

- **Caminho Progress** (Progress path): the OpenEdge DLC folder. When filled in, the program reads the `version` file (or `VERSION` / `version.txt`) and shows it in **Versão OpenEdge** (OpenEdge version). If there is no such file, it shows "não detectada" (not detected).
- **Executável OpenEdge (opcional)** (OpenEdge executable, optional): the program looks for `bin\_progres.exe`, `bin\progres.exe` or `bin\_progres` inside the DLC. You can also choose it with **Procurar…**.
- **WRKDIR (opcional)** (working directory, optional): working folder required by OpenEdge. The program passes it to the compile process as the `WRKDIR` environment variable and checks that it exists. Validation copies the generated `.p` into its own temporary folder, created in the system temporary directory, and compiles only that copy. The resulting `.r` is never executed automatically.

## 6. Analyse and read the results

1. Click **Analisar (metadata)** (Analyse). **Cancelar** (Cancel) stops the batch: items already finished keep their results and the rest are marked as cancelled.
2. Click an item in the queue to see its details in the tabs:
   - **Metadados** (Metadata): file metadata (including SHA-256 and size), version detection and segments.
   - **Hexdump**: bytes with offsets, bounded; no opcode interpretation.
   - **Símbolos** (Symbols): JSON list of the procedures found (candidate names, not code).
   - **Código .p** (Code .p): the generated `.p`. The relevant first line is `Result: ...`.
   - **Evidências** (Evidence): hashes, offsets, applied rules, confidence and limitations.
   - **Diferenças** (Differences): binary difference map; active when exactly two files are selected.
   - **Erros** (Errors): failures isolated per item; one error does not stop the batch.
3. **Abrir saída** (Open output) opens the output folder; **Exportar relatório** (Export report) saves a copy of the JSON report to a location you choose.

### `Result:` header of the `.p`

- `Result: PARTIAL NON-COMPILABLE`: the common case. The `.p` combines observed metadata and, where available, reconstructed procedures. Procedures that were not reconstructed stay as documentary text with no invented body. Do not treat this file as compilable code.
- `Result: FAMILY-VALIDATED`: the R-code belongs to the literal-assignment family (`ASSIGN var = literal.`), decoded by the product's rule. This does not prove equivalence with the original program in general.

### Main fields of the JSON report

The JSON has a top-level `result_class`, but that field is `metadata` (the inspection itself). Reconstruction fields live under `reconstruction`:

- `reconstruction.result_class`: `partial-non-compilable` or `family-validated`. `compilation-validated` only appears after OpenEdge validation.
- `reconstruction.functional_reconstruction.status`: `not-attempted`, `refused` (with `reason`) or `accepted` (ASSIGN family).
- `reconstruction.procedure_type_provenance[]`: for each reconstructed procedure with type codes, the name, the block offset and the type origin (`type_provenance`). `behaviour_evidence` is `none-for-rule`: the rule has no behavioural proof for that procedure.

## 7. Command line

### Executable self-test

```
progress-r-inspector.exe --self-test C:\data\program.r C:\data\selftest-output
```

- The output directory must not already contain `self-test.json`.
- The executable is a windowed app (no console): the result is written to `C:\data\selftest-output\self-test.json` (`"status": "pass"` or `"fail"`). Exit code `0` = pass, `2` = failed, `64` = usage error.

### Inspection with the CLI (source checkout or Python install)

Command `progress-r-inspect` (or `python -m progress_decompiler.cli`):

```
progress-r-inspect --r-code C:\data\program.r --output C:\data\out\program.relatorio.json
```

- `--output` is required. The `.p` is written next to it as `program.p`, unless `--source-output` is given.
- `--line-ending crlf|lf` and `--conflict-policy fail|suffix` use the same defaults as the GUI.
- Optional OpenEdge validation (all three options together):

```
progress-r-inspect --r-code C:\data\program.r --output C:\data\out\program.relatorio.json ^
  --openedge-executable "C:\Progress\DLC122\bin\_progres.exe" --openedge-dlc "C:\Progress\DLC122" ^
  --openedge-wrkdir "C:\data\wrk" --openedge-timeout 120
```

- There is no option to run the `.r`. The full list is in `progress-r-inspect --help`; most options serve internal research and are not needed.

## 8. Limits

- **Partial reconstructor.** Only the proven subset is reconstructed (literal assignments and a subset of FUNCTION). The rest stays documentary.
- **No database.** There is no connection and no schema. Database statements outside the subset (for example `FIND` with `WHERE`, `FOR EACH`) are refused with the reason recorded in the report.
- **Screens not reconstructed.** Windows, frames and widgets are not reconstructed. Programs with a screen appear as metadata and documentation.
- **Limited behavioural validation.** Equivalence results apply to the internal gate samples, not to the original program. Messages and `APPLY` are not compared.
- **No digital signature.** See section 1.
- **Tested on Windows 11** (Sandbox homologation environment). Windows 10 was not homologated.

## 9. Uninstall

- Use **Settings → Apps → Progress R Inspector → Uninstall**, or run `unins000.exe` in the installation folder.
- The uninstaller removes the program files and shortcuts. Your settings in `%APPDATA%\ProgressRInspector\config.json` and your output folders are **kept**; delete them manually if you want.
