# Progresso — Progress R-Code Decompiler

Atualizado: 2026-11-09.
Documento de continuidade para Build com GPT Luna.
Escopo e critérios oficiais: PRD.md e AGENTS.md.

## 1. Estado atual

- Produto atual: inspetor estrutural de R-code com recuperação textual documental em `.p` CP850.
- Descompilação funcional **geral** não demonstrada. Existe uma reconstrução funcional
  restrita a uma família controlada (`ASSIGN variável = literal.`, ver etapa D abaixo):
  decodificada só do `.r` e recompilada byte a byte nos ranges verificados. O produto
  segue inspetor/reconstrutor parcial.
- Integração: `dev` (PR #60, `stage/1-text-recovery`, integrado). `main` está
  135 commits atrás de `dev`; promoção só após o gate da Fase 1.
- Fase 0 foi fechada após probe nativo sem Evidence retornada; Fase 1 adiciona
  saída documental sem abrir o gate de opcode.
- O corpus expandido e seus gates estruturais permanecem preservados.
- PRs recentes integrados: #50 a #60.
- Suíte: `362` testes aprovados (1 opt-in PowerShell ignorado); `compileall` e
  `git diff --check` limpos.
- Branch de trabalho: `stage/4-min-reconstruction` (a partir de `dev` com o PR #65).

### Etapa 2 — experimento de stride (2026-11-09)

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

### Etapa 2 — B: alvo (variável) de cada statement (2026-11-09)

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
  família foi construído na etapa D, abaixo.

### Etapa 4 — D: reconstrução mínima (2026-11-09)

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

### Fase 1 — fechamento em stage/1-mvp-desktop-closeout (2026-11-09)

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

### Plano decidido em 2026-11-09

Ordem: 0 higiene → 1 fechar Fase 1 → 2 stride de opcode; 3 estática em paralelo.

- Etapa 0: sincronizar este documento; branch `stage/0-assign-path-admission`
  não existe mais, local nem remota (confirmado por `git ls-remote`).
- Etapa 1 (`stage/1-mvp-desktop-closeout`): concluída acima (instalador
  regenerado, Windows Sandbox aprovado, mapa RF). Gate para promover `dev` a `main`.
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

### Recuperação textual documental — branch stage/1-text-recovery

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

## 3. O que ainda NÃO está provado

- [ ] Limites e formato de uma instrução R-code.
- [ ] Opcode de ASSIGN e ligação semântica dos operandos.
- [ ] Candidato segmentar de `REPEAT loop` em `directory:1`; ainda sem
      identificação de opcode, limite ou operandos.
- [ ] Recuperação de corpos de procedures.
- [ ] Decoder de instruções por perfil validado.
- [ ] AST/IR e reconstrução de fluxo.
- [ ] Geração de .p a partir de lógica recuperada do .r; a saída atual é somente
      documental e não representa essa etapa.
- [ ] Primeiro .p reconstruído recompilável e comportamento verificado.

Estado oficial: inconclusive; opcode: not_identified. Fase 0 encerrada como
`inspector/partial reconstructor`; decoder gate continua bloqueado.
Etapa 2 (2026-11-09): regra de layout para N `ASSIGN var = literal` seguidos
(pilha de frames de 32 bytes, literal int32) validada em holdout nos dois perfis
(rodada 3), com ressalvas registradas, e o alvo (variável) de cada statement
localizado e validado em holdout (etapa B). Isso ainda não é decoder: não há
fronteira de instrução/opcode nem `.p` gerado, então o estado oficial não muda.

Subgate legado de shape: aberto para `REPEAT loop` no perfil OpenEdge 12.2.
Validação v2 estrita inicial: fechada por divergência de âncora; holdout v8
corrigido reabriu subgate de shape.
Gate de decoder/IR: bloqueado até prova de limite de instrução e operandos.

280/280 mede completude do experimento, não percentual de código recuperado.
Holdout de armazenamento/referências não equivale a holdout de opcode.

## 4. Pendências imediatas de confiabilidade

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

## 5. Próximo marco: provar ASSIGN

Executar em fatias pequenas, verificáveis.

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

- [ ] Perfis comprovados de família/versão e codepage de entrada.
- [ ] Pareamento por metadados R-code verificáveis.
- [ ] Interpretação comprovada de códigos numéricos de assinaturas.
- [ ] Declarações, variáveis, tipos, expressões e escopos.
- [ ] IF/THEN/ELSE, DO, FOR EACH, RUN e demais construções.
- [ ] Procedures complexas, parâmetros e chamadas.
- [ ] Tabelas, buffers, queries e dependências de banco/includes/PROPATH.
- [ ] Reconstrução de elementos GUI quando viável.
- [ ] Validação contra pares independentes do corpus.
- [ ] Integração da reconstrução e compilação opcional no desktop.
- [ ] Visualização avançada e navegação de offsets.
- [ ] Cancelamento de operações longas dentro de uma etapa.
- [ ] Regressões por versão e ampliação somente com amostras suficientes.
- [ ] Validação de empacotamento em ambiente limpo/CI.
- [ ] Homologação de instalação e uso em Windows-alvo.
- [ ] Documentação operacional, diagnóstico e limitações finais.
- [x] Registrar blocker nativo e fechamento honesto da Fase 0.

Fases:
0: evidência estrutural avançada; semântica ainda em investigação.
1: desktop metadata-only implementado; homologação limpa pendente.
2: reconstrução funcional bloqueada pela prova de opcode.
3: ampliação pendente.
4: produção/homologação pendente.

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

## 9. Protocolo de continuidade — Build com GPT Luna

1. Ler este documento, AGENTS.md e PRD.md.
2. Conferir git status; preservar alterações existentes.
3. Escolher primeiro item pendente da seção 4.
4. Criar branch stage/0-<marco> a partir da integração atual.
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

Para cada entrega, acrescentar:
- Data e branch:
- Objetivo:
- Arquivos alterados:
- Evidências e hashes:
- Testes executados/resultados:
- Commit/PR, se autorizado:
- Limitações:
- Próxima ação:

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
