# Piloto de estoque de acabados — issue #15

## Resultado do ensaio técnico

O ensaio executou a API da versão `b5288d7` com um banco SQLite de piloto criado do zero e migrado até `0010`. Usou contas de administrador, coleta e produção e produtos fictícios de uma única categoria. Os bancos e as credenciais ficaram em um diretório temporário separado.

| Variação | Inicial | Entrada | Expedição | Perda | Ajuste | Saldo conferido | Movimentos |
|---|---:|---:|---:|---:|---:|---:|---:|
| PIL-CAS-AZ · casal azul | 10 | 18 | 7 | 1 | 0 | 20 | 4 |
| PIL-QUE-BR · queen branco | 6 | 5 | 2 | 0 | −1 | 8 | 4 |

A recontagem fictícia do queen encontrou 8 peças frente às 9 registradas. O administrador lançou um ajuste de −1 com motivo. A soma das variações no extrato conferiu com o saldo dos dois itens. A tentativa de saída acima do saldo e o ajuste pela conta de coleta foram recusados. O reenvio da entrada retornou o mesmo lançamento. A conta de produção teve a consulta recusada conforme as permissões atuais.

O script de backup gerou uma cópia do SQLite. A API foi aberta sobre uma restauração em outro arquivo. O login e a leitura com os perfis autorizados funcionaram. Os saldos, os oito movimentos e seus detalhes foram recuperados. As verificações de integridade e chaves estrangeiras passaram.

## Aceite presencial na confecção

1. Escolher uma categoria e algumas variações com identificação física clara. Definir quem registra operações e quem revisa as diferenças.
2. Contar cada variação e registrar o saldo inicial. Usar apenas lançamentos da categoria escolhida durante a semana de piloto.
3. Registrar o recebimento físico, a expedição e as perdas. Conferir diariamente se cada documento ou registro de operação tem o movimento correspondente.
4. No fechamento da semana, contar novamente antes dos ajustes. Registrar por item a contagem física, o saldo do sistema, a diferença, sua causa e o ID do ajuste quando necessário.
5. Gerar um backup com `python -m backend.scripts.backup_sqlite` e o `DATABASE_URL` apontando para o banco do piloto. Restaurar para outro arquivo, abrir a API apontada para a cópia e conferir os saldos e o extrato por item.
6. Registrar responsáveis, período, categoria, diferenças apuradas e resultado da restauração. Aprovar quando toda divergência estiver explicada e o saldo reconciliado bater com a contagem física.

| Código e variação | Contagem física | Saldo antes do ajuste | Diferença | Causa e ID do ajuste | Saldo conciliado |
|---|---:|---:|---:|---|---:|
| Preencher durante o piloto | | | | | |

**Situação:** ensaio técnico concluído. Semana de uso, contagem física e aceite presencial pendentes.

## Evolução — tecidos e notas de fornecedores

Planejar um fluxo de matéria-prima com seu próprio aceite. A premissa é registrar notas recebidas de fornecedores e importar XML de NF-e. Emissão de documentos fiscais fica fora desta evolução inicial.

| Entrega | Critério de aceite |
|---|---|
| Cadastro de tecidos | Código, tipo, cor, largura e unidade de controle definidos. Lotes e rolos rastreáveis quando aplicáveis. |
| Registro da entrada de notas | Vincular fornecedor, chave e itens da nota aos tecidos cadastrados. Reimportar o mesmo XML apresenta o registro existente. |
| Conferência do recebimento | A importação abre uma conferência. Só a quantidade fisicamente aceita gera movimento no estoque, com vínculo com nota e lote. Divergências e recebimentos parciais ficam registrados. |
| Unidades de compra e estoque | Quando a nota trouxer rolos e o controle usar metros, registrar a metragem conferida por rolo. A conversão mantém visíveis a quantidade da nota e a quantidade recebida. |
| Saídas e conciliação | Registrar baixas para corte, perdas e devoluções com motivo, quantidade, lote e responsável. Testar um recebimento parcial e rastrear o saldo desde a nota até as baixas. |

Exemplo de aceite: a nota indica 3 rolos e a equipe recebe 2, com 50 m e 48 m. Ao confirmar, entram 98 m, com um rolo pendente. Reimportar o XML ou reenviar a confirmação mantém a entrada em 98 m. Ao receber o terceiro rolo, a metragem efetivamente conferida gera uma segunda entrada vinculada à mesma nota.
