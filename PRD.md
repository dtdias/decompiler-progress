# PRD — Progress R-Code Decompiler

**Versão:** 1.1 — definição da pasta `referencias/` e dos tipos de arquivo  
**Tipo:** aplicativo desktop executável para Windows  
**Stack proposta:** Python 3.12+, PySide6, PyInstaller  
**Entrada:** arquivos binários `.r` de Progress/OpenEdge ABL  
**Base de estudo:** pasta completa `referencias/`, incluindo todos os arquivos `.r`, `.w` e `.p` em suas subpastas  
**Saída:** código ABL reconstruído `.p`, codificado em CP850, e relatórios técnicos  
**Status:** especificação de produto; viabilidade de descompilação funcional depende de prova de conceito.

## 1. Visão e problema

Criar uma ferramenta local com interface gráfica para receber um ou vários `.r` compilados e recuperar a maior quantidade possível de código Progress ABL legível, incluindo declarações, procedures, parâmetros, expressões, comandos e fluxo de controle. O usuário deve obter um `.p` em CP850 acompanhado de evidências do que foi efetivamente recuperado.

**Restrição fundamental:** um `.r` não é um `.p` codificado de outra forma. É R-code compilado. Texto, símbolos e referências podem estar presentes, mas recuperar integralmente a lógica exige interpretar estruturas e instruções binárias específicas da versão. Comentários, formatação e informações descartadas na compilação podem ser irrecuperáveis. O software **não deve anunciar descompilação completa** quando gerar apenas extração de strings ou esqueleto de fonte.

## 2. Conceitos obrigatórios: arquivos binários e arquivos-fonte

No Progress/OpenEdge ABL, os arquivos cumprem papéis distintos:

| Extensão | Papel no projeto | Momento no ciclo de compilação |
|---|---|---|
| `.p` | **Arquivo-fonte ABL**, contendo código editável como declarações, comandos, procedures e lógica de aplicação. | **Antes da compilação.** Pode servir de entrada ao compilador e gerar R-code. |
| `.w` | **Arquivo-fonte ABL**, comumente associado a programas, janelas e componentes de interface criados no AppBuilder/ambientes GUI; também contém código-fonte textual. | **Antes da compilação.** Pode ser compilado para R-code. |
| `.r` | **Arquivo binário compilado (R-code)**, produzido pelo compilador do Progress/OpenEdge a partir de fontes ABL e das configurações/dependências pertinentes. | **Depois da compilação.** Não é texto ABL e não deve ser tratado como simples arquivo de outra codepage. |

**Relação esperada:** `programa.p` → compilação → `programa.r`, ou `programa.w` → compilação → `programa.r`. A extensão de origem do `.r` poderá ser identificada por metadados, nome ou associação no corpus, mas isso deve ser validado; nem todo `.r` encontrará necessariamente seu fonte na pasta.

**Objetivo do descompilador:** receber um `.r` (binário) e tentar reconstruir um novo `.p` (fonte textual) em CP850. A extensão `.p` de saída é requisito do produto, inclusive quando o `.r` foi compilado originalmente de um `.w`; nesses casos, pode haver elementos de interface não recuperáveis ou não expressáveis de modo equivalente em `.p`.

### 2.1. A pasta inteira `referencias/` é a base de estudo

A **fonte de referência não será um único arquivo** e tampouco somente o par `matador.w`/`matador.r`: **será a pasta completa, obrigatoriamente chamada `referencias/`, com todos os seus arquivos e subdiretórios**. O programa de análise de corpus deverá percorrê-la **recursivamente** e indexar todos os arquivos `.r`, `.p` e `.w` encontrados. Outros tipos de arquivo poderão ser inventariados como materiais auxiliares, sem presumir que sejam fonte ABL.

Exemplo de estrutura aceita (ilustrativa, sem impor nomes fixos):

```text
progress-decompiler/
  referencias/
    matador.r          # binário compilado
    matador.w          # fonte original antes da compilação
    financeiro/
      contas.p         # fonte original antes da compilação
      contas.r         # binário compilado
    telas/
      cadastro.w       # fonte original antes da compilação
      cadastro.r       # binário compilado
    legados/
      rotina.r         # binário sem fonte correspondente conhecido
    exemplos_adicionais/
      teste.p          # fonte sem binário correspondente conhecido
```

Regras de indexação, correspondência e estudo:

1. **Ler toda a árvore da pasta** `referencias/` de forma recursiva, sem depender de uma lista fixa de arquivos.
2. **Classificar cada arquivo** por extensão, caminho relativo, tamanho e hash: `.r` = binário; `.w` e `.p` = fontes pré-compilação.
3. **Associar pares e grupos** primeiramente pelo mesmo caminho relativo e nome-base, depois por metadados verificáveis do R-code; opcionalmente aceitar um `manifest.json` para associações explícitas.
4. **Aceitar arquivos órfãos:** um `.r` sem `.p`/`.w` e um fonte sem `.r` deverão aparecer no inventário, sem causar falha global.
5. **Tratar ambiguidades:** quando houver `programa.p` e `programa.w` para `programa.r`, ou nomes repetidos em subpastas, registrar múltiplos candidatos e solicitar/usar associação explícita, sem escolher arbitrariamente.
6. **Comparar o conteúdo** dos fontes `.p`/`.w` com os dados do `.r` correspondente para investigar a estrutura binária, tipos, símbolos, parâmetros, instruções, offsets e fluxo de controle.
7. **Nunca copiar o fonte de referência para simular uma descompilação.** Os fontes originais constituem a verdade de referência para medir a qualidade do reconstruído; a operação real deve funcionar com o `.r` como única entrada de código.
8. **Preservar a pasta inteira sem alterações**: leitura apenas, sem renomear, sobrescrever ou regravar os arquivos originais.
9. **Gerar índice do corpus e relatório de cobertura**: quantidade de `.r`, `.p`, `.w`, pares resolvidos, ambiguidades, arquivos órfãos, versões/codepages identificadas e construções ABL cobertas.
10. **Separar codepages:** detectar/registrar a codificação textual de cada fonte de referência, interpretar os segmentos binários conforme seu formato e sempre emitir o novo `.p` solicitado em CP850.

A pasta `referencias/` é **obrigatória no ambiente de pesquisa, desenvolvimento e validação** do motor de descompilação; após o motor estar desenvolvido, o executável poderá realizar análises de `.r` novos sem o corpus de referência presente. Na interface, a pasta de referências padrão será `./referencias` (ao lado da aplicação), com opção de apontar para outro caminho caso o projeto seja movido.

### 2.2. Análise inicial disponível

Foi localizado um par de exemplo: `matador.w` (36.431 bytes, fonte pré-compilação) e `matador.r` (103.180 bytes, binário compilado), além do inspetor inicial `progress_r_inspector.py` e relatório prévio. No fonte `.w`, caracteres acentuados foram lidos corretamente em CP850; no `.r` há evidências de metadados de codepage distintos. Os 12 nomes de `PROCEDURE` do fonte são identificáveis no binário, sem que isso demonstre a recuperação funcional de seus corpos. Esse par serve como **um dos exemplos** da pasta inteira, nunca como a única base de estudo.

## 3. Público-alvo e proposta de valor

**Usuários:** desenvolvedores e administradores de sistemas Progress/OpenEdge, equipes de sustentação e migração de sistemas legados com autorização para analisar os binários.

**Valor:** inventariar R-code; recuperar componentes do fonte quando possível; facilitar auditoria e reconstrução orientada por evidência; reduzir esforço manual; exportar texto CP850 compatível com ambientes legados.

## 4. Escopo

### Incluído

1. Interface desktop em português com seleção por arquivos, pasta e arrastar/soltar.
2. Processamento unitário e em lote de `.r`, com subpastas opcionais.
3. Inspeção binária somente leitura: tamanho, hash SHA-256, identificadores, referências, strings, offsets e sinais de versão.
4. Parsers específicos por família de versão de R-code, selecionados somente quando identificados/validados.
5. Recuperação progressiva de procedures, parâmetros, tipos, variáveis, tabelas, queries, expressões e fluxo de controle, de acordo com a cobertura real dos parsers.
6. Reconstrução sintática ABL, geração de `.p` CP850 e relatório JSON/HTML ou TXT por arquivo.
7. Classificação explícita de saída: **Metadados**, **Parcial não compilável**, **Compilável não validado**, **Validado por compilação**.
8. Indexação recursiva obrigatória de **toda a pasta `referencias/`** durante desenvolvimento/testes, incluindo fontes `.p`/`.w` pré-compilação e binários `.r`; comparação por pares quando disponíveis e validação de compilação por instalação local do OpenEdge, quando disponível.
9. Distribuição como `.exe` e instalador Windows obrigatório, sem exigir Python instalado.

### Fora do escopo da primeira versão

- Garantia de recuperação bit a bit ou texto idêntico ao fonte original.
- Restauração de comentários originais, indentação ou nomes descartados pelo compilador.
- Compatibilidade declarada com todas as versões do OpenEdge sem amostras e testes.
- Execução automática do `.r` recebido ou conexão automática com bancos.
- Remoção de proteções, quebra de licenças ou manipulação de arquivos sem autorização.

## 5. Jornada principal

1. O usuário abre o executável e adiciona `.r` ou seleciona uma pasta.
2. Escolhe o diretório de saída, mantendo **CP850** como padrão obrigatório no MVP; na primeira execução, o destino padrão é `C:\`.
3. O aplicativo lê da configuração o caminho da pasta-base de estudo; por padrão, usa `<pasta de instalação do programa>\referencias`. Pode opcionalmente receber a versão do Progress e o caminho do executável OpenEdge para validação. No uso operacional, o corpus de referência não é exigido para cada `.r` novo.
4. Clica em **Analisar e reconstruir**.
5. O sistema gera identificação, coleta evidências, executa parser conhecido, monta representação intermediária (AST/IR) e tenta produzir ABL.
6. Cada resultado exibe percentual de símbolos reconhecidos, construções interpretadas, regiões não identificadas e nível de confiança por trecho.
7. O programa grava `.p` quando há código reconstruído; se não houver base suficiente, marca como **não reconstruído** e gera relatório, sem disfarçar strings como código-fonte.
8. Se solicitado e possível, tenta compilar o `.p` em ambiente isolado configurado pelo usuário, registrando erros e status real.

### Configuração persistente

- O arquivo de configuração do usuário deve ser `%APPDATA%\ProgressRInspector\config.json`.
- A configuração deve conter, no mínimo, `output_directory`, `references_directory`, `recursive_scan`, `rcode_profile`, `conflict_policy`, `openedge_executable`, `openedge_version` e `output_encoding`.
- `output_directory` padrão deve ser `C:\`; se o sistema não tiver permissão de escrita, informar erro claro e não escolher outro destino silenciosamente.
- `references_directory` padrão deve ser `<pasta de instalação do programa>\referencias`; o caminho deve ser lido da configuração, não ficar fixo na interface.
- Primeira execução deve criar configuração com defaults. Configuração ausente ou inválida deve restaurar defaults, registrar diagnóstico e permitir correção pela interface.
- Alterações feitas pela interface devem sobreviver ao reinício do programa; configurações do usuário não devem ser gravadas dentro de `Program Files` ou sobrescrever arquivos instalados.

## 6. Requisitos funcionais

| ID | Prioridade | Requisito | Critério de aceite |
|---|---|---|---|
| RF-01 | P0 | Adicionar/remover arquivos `.r`, pasta e arrastar/soltar | A lista mostra caminho, tamanho e status; ignora entradas inválidas com mensagem clara |
| RF-02 | P0 | Inspeção estática sem executar R-code | SHA-256, cabeçalho em hex, strings e referências exportados com offsets |
| RF-03 | P0 | Detector de versão/família e codepage do R-code | Retorna valor detectado e evidência, ou `desconhecido`, sem presumir um padrão universal |
| RF-04 | P0 | Recuperar procedures e assinaturas identificáveis | Com `matador.r`, identificar os 12 nomes conhecidos; tipos numéricos desconhecidos permanecem não interpretados |
| RF-05 | P0 | Modo em lote e logs | Cada arquivo tem progresso, resultado independente e diagnóstico de falhas |
| RF-06 | P0 | Exportação em CP850 | Arquivo salvo usando `encoding='cp850'`, sem substituição silenciosa de caracteres não representáveis |
| RF-07 | P0 | Rastreamento de proveniência | Cada elemento reconstruído relaciona offsets, regra/parser e grau de confiança |
| RF-08 | P0 | Saída honesta | Não gerar instruções ABL supostamente recuperadas sem evidência; trechos indecidíveis ficam sinalizados |
| RF-09 | P1 | Parser de segmentos e instruções por versão | Deve demonstrar interpretação verificável de opcode/operando em amostras controladas |
| RF-10 | P1 | Reconstrução de estruturas de controle | Suporte gradual a `IF/THEN/ELSE`, `DO`, `FOR EACH`, `ASSIGN`, `RUN` e expressões, com testes por construção |
| RF-11 | P1 | Gerar `.p` a partir de AST/IR | Preservar a lógica provada; documentar ausências; marcar compilabilidade corretamente |
| RF-12 | P1 | Indexar recursivamente toda a pasta `referencias/` e comparar fontes pré-compilação `.p`/`.w` com binários `.r` | Relatar todos os arquivos, pareamentos confirmados, ambiguidades, órfãos, correspondência de símbolos/estruturas e diferenças normalizadas; nunca usar o fonte pareado para falsificar resultado |
| RF-13 | P1 | Validação opcional via OpenEdge | Compilar cópia do `.p` em diretório temporário configurado e registrar mensagens, sem substituir o original |
| RF-14 | P2 | Visualizador avançado | Abas de hexdump, segmentos, árvore de procedures, código reconstruído e diff |
| RF-15 | P2 | Perfil de versões múltiplas | Plugins de parser versionados, habilitados somente após testes com corpus correspondente |
| RF-16 | P0 | Configuração persistente de saída, referências e validação | Criar/ler `%APPDATA%\ProgressRInspector\config.json`, usar `C:\` como saída padrão, usar `<pasta de instalação>\referencias` como referência padrão e preservar alterações após reinício |

### Regras de exportação e nomeação

- Padrão: `entrada.r` → `C:\entrada.p` e `C:\entrada.relatorio.json`; configuração pode alterar destino.
- Preservar diretórios relativos no modo recursivo; não sobrescrever por padrão. Conflitos exigem renomeação ou confirmação.
- A saída `.p` deve ser **texto em CP850**, preferencialmente com fim de linha CRLF no Windows, configurável.
- O **charset do R-code de entrada não é necessariamente CP850**: identificar e tratar corretamente os segmentos textuais; somente o arquivo final será codificado em CP850.
- Se um caractere não couber em CP850, reportar o ponto exato e oferecer correção manual/abortamento; nunca converter silenciosamente para `?`.
- Se o `.r` tiver origem em `.w`, o relatório deve informar que artefatos visuais e metadados de interface podem demandar reconstrução própria. O formato `.p` permanece a saída solicitada.

## 7. Interface gráfica

**Janela principal:**

- Cabeçalho: nome do produto, versão, ajuda.
- Painel de entrada: **Adicionar .r**, **Adicionar pasta**, **Remover**, **Limpar**.
- Lista: arquivo, tamanho, versão estimada, codepage, etapa atual, resultado.
- Configurações: pasta de saída (padrão: `C:\`); pasta inteira `referencias/` (padrão: `<pasta de instalação>\referencias`, persistido em `%APPDATA%\ProgressRInspector\config.json`); perfil de R-code; opção de validação OpenEdge; política para conflitos.
- Ações: **Analisar e reconstruir**, **Cancelar**, **Abrir saída**, **Exportar relatório**.
- Painel inferior com progresso agregado, logs, avisos e contadores.
- Área de detalhes com abas **Metadados**, **Símbolos**, **Código `.p`**, **Referências (pasta inteira)**, **Diferenças**, **Erros**. A aba Referências exibe árvore recursiva, `.r` compilados, `.w`/`.p` fontes, pares, órfãos e conflitos.

A interface não deve travar durante trabalhos longos; análises serão executadas em workers isolados, com cancelamento seguro.

## 8. Arquitetura técnica sugerida

**Tecnologias:** Python 3.12+, PySide6 (UI), `struct`/`memoryview`/`mmap` (leitura binária), `hashlib` (integridade), `dataclasses` ou Pydantic (modelos), `pytest` (testes), PyInstaller (empacotamento Windows). Sem dependência obrigatória de OpenEdge para inspeção e extração de metadados.

**Módulos:**

```text
progress-decompiler/
  app.py
  gui/{main_window.py,workers.py,widgets.py}
  core/{detector.py,reader.py,segments.py,symbols.py,ir.py,decompiler.py}
  core/parsers/{base.py,version_profiles/}
  exporters/{abl_writer.py,report_writer.py,encoding.py}
  validators/{source_compare.py,openedge_compile.py}
  config/{settings.py,paths.py}
  packaging/{desktop_entry.py,progress_r_inspector.spec,installer.iss}
  tests/{test_metadata.py,test_cp850.py,test_parsers.py,test_roundtrip.py}
  referencias/                 # pasta inteira: .r binários e .p/.w fontes, com subpastas
  corpus/{indexer.py,pair_matcher.py,manifest.py}
  docs/{format_observations.md,known_limitations.md}
```

**Pipeline:** `arquivo .r → inventário/hash → identificação de versão/codepage → parse de segmentos → símbolos/opcodes → representação intermediária → reconstrução de fluxo/AST → gerador ABL → codificação CP850 → validação → .p + relatório`.

**Princípio técnico:** não concluir que strings reconhecíveis descrevem a ordem de execução. Toda instrução gerada deve estar vinculada a uma regra de decodificação validada. Extratores heurísticos não se confundem com o descompilador.

## 9. Estratégia de engenharia reversa usando **toda a pasta** `referencias/`

1. Percorrer recursivamente `referencias/`, indexando **todos** os `.r` (binários compilados) e `.p`/`.w` (fontes pré-compilação), identificando automaticamente pares, órfãos e nomes ambíguos. Suportar `manifest.json` opcional por par ou central, com versão Progress/OpenEdge, plataforma, GUI/TTY, codepages, opções de compilação, hashes e arquivos associados.
2. Para **cada** `.r` encontrado, catalogar bytes e segmentos do binário: cabeçalho, tabelas, referências a source/`PROC`, dados textuais, possíveis índices, opcodes e offsets.
3. Compilar **programas controlados mínimos** quando houver OpenEdge licenciado: um `ASSIGN`, um `IF`, um `FOR EACH` etc., modificando somente uma construção por caso.
4. Fazer comparação diferencial entre `.r` de testes controlados para mapear regiões com significado estável, evitando inferir opcodes a partir de coincidências em strings.
5. Desenvolver um parser por perfil e construir uma IR com escopo, variáveis, tipos, operações, fluxo e referências de origem.
6. Converter IR em sintaxe ABL. Tratar trechos desconhecidos como lacunas explícitas, não como instruções inventadas.
7. Validar contra **todos os pares reais que puderem ser estabelecidos** na pasta inteira, sem reutilizar o fonte original na geração: fonte serve como **oráculo de teste**, não como entrada escondida do motor.
8. Ampliar cobertura de versões apenas com golden samples suficientes e evidências reproduzíveis.

**Verificação inicial obrigatória:** reproduzir identificação dos 12 procedimentos em `matador.r` e evidenciar que isso é extração estrutural, não recuperação do corpo das procedures. Após isso, demonstrar a primeira reconstrução funcional em exemplos sintéticos mínimos.

## 10. Qualidade, segurança e operação

- Processamento 100% local, por padrão; nenhuma transmissão de código a serviços externos.
- Ler `.r` como dados não confiáveis, sem executá-los; validar limites de segmentos, offsets, tamanhos e referências internas.
- Isolar validação opcional de compilação e executá-la somente após consentimento/configuração; nunca executar o programa compilado de forma automática.
- Proteger fontes e binários originais de alteração; criar saídas apenas no destino escolhido.
- Registrar stack trace para diagnóstico técnico sem expor dados sensíveis na interface; permitir relatório depurado.
- Suportar cancelamento, arquivos truncados, ausência de espaço em disco e colisões de nomes.
- Exibir resultados parciais por arquivo sem abortar todo o lote.
- O `.exe` deve abrir em Windows limpo sem Python pré-instalado; validar dependências empacotadas em CI.
- A construção final deve gerar executável PyInstaller e instalador Inno Setup.
- O empacotamento deve usar lista explícita de arquivos permitidos e ignorar todo arquivo/caminho coberto por `.gitignore`; nunca copiar o workspace inteiro.
- O instalador não deve incluir `referencias/`, caches, ambientes virtuais, logs, artefatos de build, segredos ou outros arquivos ignorados pelo `.gitignore`.

## 11. Indicadores e critérios de aceite do MVP

**MVP de inspeção:**

- Varredura recursiva integral de `referencias/`, com classificação de `.r` como binário compilado e de `.w`/`.p` como fontes pré-compilação; emitir índice com pares, órfãos e ambiguidades.
- Abrir `matador.r` e detectar todos os 12 nomes de procedures presentes em um dos exemplos do corpus.
- Registrar SHA-256, offsets, possíveis codepages e estruturas reconhecidas.
- Processar 20 arquivos de teste consecutivamente sem modificar originais; falhas isoladas por item.
- Gerar relatórios reprodutíveis e nunca marcar uma extração de strings como código compilável.
- Confirmar em teste automatizado os bytes CP850 e a integridade de caracteres acentuados dos `.p` efetivamente emitidos.
- Gerar `.exe` inicializável no Windows-alvo escolhido.
- Gerar instalador Inno Setup instalável em Windows limpo, contendo somente arquivos permitidos e necessários ao runtime.

**Gate para declarar “descompilação funcional”:** em corpus independente, reconstruir instruções/fluxo de controle com evidência e produzir pelo menos um `.p` que compile no OpenEdge de referência, com comportamento esperado nos testes. Se esse gate falhar, o produto permanece classificado como **inspetor/reconstrutor parcial**, não como descompilador completo.

## 12. Roadmap

| Fase | Entregável | Condição para avançar |
|---|---|---|
| 0 — Viabilidade | Análise dos pares, matriz de versões, mapeamento de riscos | Evidência de estruturas estáveis além de strings |
| 1 — MVP desktop | UI, fila, inspeção, configuração, exportação de metadados, relatórios, empacotamento `.exe` | Testes RF-01 a RF-08 e RF-16 concluídos |
| 2 — Reconstrução inicial | Parser de uma família de R-code, IR e gerador CP850 para subconjunto ABL | Casos mínimos recompiláveis |
| 3 — Ampliação | Procedures complexas, fluxo, tabelas, queries e GUI quando viável | Melhorias validadas contra pares independentes |
| 4 — Produção | Instalador Inno Setup, documentação, diagnóstico, testes de regressão por versão | Homologação por usuários e ambiente-alvo |

## 13. Riscos e decisões pendentes

1. **Formato fechado/variável:** não há base para prometer recuperação universal; adotar perfis por versão e prova de conceito.
2. **Perda de informação:** comentários, formatação, nomes e detalhes de preprocessing podem não sobreviver à compilação.
3. **Fonte `.w` x saída `.p`:** código com widgets/formulários pode exigir formato/recursos associados; reportar limitações.
4. **Codepages diferentes:** fonte de referência CP850, texto compilado possivelmente ISO8859-1; separar decodificação de entrada de codificação de saída.
5. **Dependências externas:** recompilação pode exigir versão específica do OpenEdge, PROPATH, includes e conexão de banco; relatar impedimentos separadamente dos erros de descompilação.
6. **Licenciamento e autorização:** operar somente sobre arquivos que o usuário tem direito de analisar.

## 14. Definição de pronto

O produto estará pronto quando existir um executável Windows e instalador Inno Setup, ambos gerados ao final da construção, com interface responsiva, seleção e processamento em lote de `.r`, configuração persistente, registros reproduzíveis de análise, exportação CP850 segura e transparência inequívoca sobre o grau de reconstrução. O pacote final deve excluir arquivos ignorados pelo `.gitignore` e qualquer conteúdo do corpus de referência. A alegação comercial de “descompilador de `.r` para `.p`” somente será permitida após comprovação de recuperação funcional, não apenas de strings e assinaturas.

## 15. Referências técnicas

- Progress OpenEdge — R-code: https://docs.progress.com/bundle/openedge-abl-manage-applications/page/R-code.html
- Progress OpenEdge — RCODE-INFO: https://documentation.progress.com/output/ua/OpenEdge_latest/dvref/rcode-info-handle.html
- Progress OpenEdge — `CODEPAGE` de R-code: https://docs.progress.com/bundle/openedge-abl-reference-128/page/CODEPAGE-attribute.html
- Progress OpenEdge — Codepage de stream: https://documentation.progress.com/output/ua/OpenEdge_latest/dpspr/stream-code-page-%28-cpstream%29.html
- Progress OpenEdge — Debug listing e fontes: https://docs.progress.com/bundle/openedge-abl-troubleshoot-applications-128/page/Debug-listing-generation-from-r-code.html
