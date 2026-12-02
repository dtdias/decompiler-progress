# Guia de uso — Progress R Inspector

Guia prático da versão 0.5.1 (Windows). O programa lê arquivos `.r` (R-code compilado do OpenEdge/Progress) como dados e gera um relatório JSON e um `.p` documental. Ele não executa `.r`, não lê banco de dados e não gera código compilável em geral. Limites na seção [Limites](#limites).

## 1. Instalar

- Use `progress-r-inspector-setup.exe`. A instalação é **por usuário** (não pede administrador) e vai para `%LOCALAPPDATA%\Programs\Progress R Inspector`.
- O instalador e o `.exe` **não são assinados digitalmente**. O Windows SmartScreen pode mostrar "Windows protegeu o computador". Confirme a origem do arquivo (hash publicado na release) e escolha "Mais informações" → "Executar assim mesmo" apenas se confiar na origem.
- Ao final do instalador há a opção de abrir o programa. Atalhos são criados no menu Iniciar e na área de trabalho.
- Python não é necessário: o executável é autocontido.

## 2. Primeira execução

- A janela tem uma fila de entrada, um bloco de configurações, botões de ação e sete abas de detalhe.
- A configuração do usuário fica em `%APPDATA%\ProgressRInspector\config.json`. Ela é preservada ao desinstalar.

## 3. Adicionar arquivos `.r`

- **Adicionar .r**: escolhe um ou mais arquivos `.r`. Outras extensões são recusadas.
- **Adicionar pasta**: varre a pasta. Marque **Recursão → Incluir subpastas** antes de adicionar se quiser subpastas.
- **Remover** remove a seleção; **Limpar** esvazia a fila.

## 4. Pasta de saída

- Campo **Saída** (padrão `C:\`). Os arquivos gerados são `<nome>.relatorio.json` e `<nome>.p`.
- Por que `C:\` pode falhar: escrever na raiz do disco normalmente exige administrador. Sem permissão o programa mostra "Sem permissão para gravar em ... — escolha outra pasta de saída" e não grava nada.
- Escolha uma pasta sua, por exemplo `%USERPROFILE%\Documents\progress-r-saida`, pelo botão **Procurar…**. A pasta não precisa existir; o programa a cria e testa a gravação antes de começar.
- **Conflitos**:
  - *Recusar sobrescrita* (padrão): se já existir `<nome>.p` ou `<nome>.relatorio.json`, o item é recusado e nada é apagado.
  - *Adicionar sufixo*: grava `<nome>.1.p` e `<nome>.1.relatorio.json`, sem sobrescrever.
- **Quebra de linha do .p gerado**: *Windows (CRLF)* (padrão) ou *Unix/Linux (LF)*.

## 5. Caminho Progress, executável e WRKDIR (opcionais)

Sem eles, o programa só inspeciona e gera o `.p` documental. A validação por compilação no OpenEdge só roda se os três campos estiverem preenchidos:

- **Caminho Progress**: pasta DLC da instalação OpenEdge. Ao preencher, o programa lê o arquivo `version` (ou `VERSION`/`version.txt`) e mostra em **Versão OpenEdge**. Se não houver esse arquivo, aparece "não detectada".
- **Executável OpenEdge (opcional)**: o programa procura `bin\_progres.exe`, `bin\progres.exe` ou `bin\_progres` dentro do DLC. Pode ser escolhido manualmente com **Procurar…**.
- **WRKDIR (opcional)**: pasta de trabalho exigida pelo OpenEdge; o programa a passa ao processo de compilação como variável de ambiente `WRKDIR` e confere se ela existe. A validação copia o `.p` gerado para uma pasta temporária própria, criada no diretório temporário do sistema, e compila só essa cópia. O `.r` resultante não é executado automaticamente.

## 6. Analisar e ler os resultados

1. Clique em **Analisar (metadata)**. O botão **Cancelar** interrompe o lote: itens já concluídos mantêm seus resultados e os demais ficam como cancelados.
2. Clique em um item da fila para ver os detalhes nas abas:
   - **Metadados**: metadados do arquivo (incluindo SHA-256 e tamanho), detecção de versão e segmentos.
   - **Hexdump**: bytes com offsets, limitado; sem interpretação de opcodes.
   - **Símbolos**: lista JSON das procedures encontradas (nomes candidatos, não código).
   - **Código .p**: o `.p` gerado. Primeira linha relevante: `Result: ...`.
   - **Evidências**: hashes, offsets, regras aplicadas, confiança e limitações.
   - **Diferenças**: mapa de diferenças binárias; ativo ao selecionar exatamente dois arquivos.
   - **Erros**: falhas isoladas por item; um erro não interrompe o lote.
3. **Abrir saída** abre a pasta de saída; **Exportar relatório** salva uma cópia do relatório JSON escolhida por você.

### Cabeçalho `Result:` do `.p`

- `Result: PARTIAL NON-COMPILABLE`: caso comum. O `.p` mistura metadados observados e, quando houver, procedures reconstruídas. Procedures sem reconstrução ficam como texto documental, sem corpo inventado. Este arquivo não deve ser tratado como código compilável.
- `Result: FAMILY-VALIDATED`: o R-code pertence à família de atribuições com literal (`ASSIGN var = literal.`), decodificada pela regra do produto. Isso não prova equivalência com o programa original em geral.

### Campos principais do relatório JSON

O JSON tem `result_class` no topo, mas esse campo é `metadata` (a inspeção em si). Os campos de reconstrução ficam dentro de `reconstruction`:

- `reconstruction.result_class`: `partial-non-compilable` ou `family-validated`. Não há `compilation-validated` sem a validação OpenEdge.
- `reconstruction.functional_reconstruction.status`: `not-attempted`, `refused` (com `reason`) ou `accepted` (família ASSIGN).
- `reconstruction.procedure_type_provenance[]`: para cada procedure reconstruída com códigos de tipo, o nome, o offset do bloco e a origem do tipo (`type_provenance`). O campo `behaviour_evidence` vale `none-for-rule`: a regra não tem prova de comportamento para essa procedure.

## 7. Linha de comando

### Autoteste do executável

```
progress-r-inspector.exe --self-test C:\dados\programa.r C:\dados\saida-teste
```

- O diretório de saída não pode já conter `self-test.json`.
- O executável é de janela (sem console): o resultado fica em `C:\dados\saida-teste\self-test.json` (`"status": "pass"` ou `"fail"`). O código de saída é `0` (passou), `2` (falhou) ou `64` (uso incorreto).

### Inspeção pela CLI (código-fonte ou instalação Python)

Comando `progress-r-inspect` (ou `python -m progress_decompiler.cli`):

```
progress-r-inspect --r-code C:\dados\programa.r --output C:\dados\saida\programa.relatorio.json
```

- `--output` é obrigatório. O `.p` vai ao lado, com nome `programa.p`, a menos que `--source-output` seja informado.
- `--line-ending crlf|lf` e `--conflict-policy fail|suffix` seguem os mesmos padrões da GUI.
- Validação opcional no OpenEdge (os três juntos):

```
progress-r-inspect --r-code C:\dados\programa.r --output C:\dados\saida\programa.relatorio.json ^
  --openedge-executable "C:\Progress\DLC122\bin\_progres.exe" --openedge-dlc "C:\Progress\DLC122" ^
  --openedge-wrkdir "C:\dados\wrk" --openedge-timeout 120
```

- Não há opção para executar o `.r`. Todos os argumentos disponíveis estão em `progress-r-inspect --help`; a maioria serve à pesquisa interna e não precisa ser usada.

## 8. Limites

- **Reconstrutor parcial.** Só o subconjunto comprovado é reconstruído (atribuições com literal e um subconjunto de FUNCTION). O restante permanece documental.
- **Sem banco de dados.** Não há conexão nem esquema. Comandos de banco fora do subconjunto (por exemplo `FIND` com `WHERE`, `FOR EACH`) são recusados com motivo registrado no relatório.
- **Telas não reconstruídas.** Janelas, frames e widgets não são reconstruídos. Programas com tela aparecem como metadados e documentação.
- **Validação comportamental limitada.** Os resultados de equivalência valem para as amostras do gate interno, não para o programa original. Mensagens e `APPLY` não são comparados.
- **Sem assinatura digital.** Veja a seção 1.
- **Testado em Windows 11** (ambiente de homologação em Sandbox). Windows 10 não foi homologado.

## 9. Desinstalar

- Use **Configurações → Aplicativos → Progress R Inspector → Desinstalar**, ou `unins000.exe` na pasta de instalação.
- O desinstalador remove os arquivos do programa e os atalhos. Sua configuração em `%APPDATA%\ProgressRInspector\config.json` e as pastas de saída **são preservadas**; apague-as manualmente se quiser.
