
import { NextRequest, NextResponse } from 'next/server';
import pool from '@/lib/db';

export async function GET(request: NextRequest) {
  try {
    const { searchParams } = new URL(request.url);

    const inicio = searchParams.get('inicio');
    const fim = searchParams.get('fim');
    const setor = searchParams.get('setor');
    const funcionario = searchParams.get('funcionario');

    const conn = await pool.getConnection();

    try {
      // Construção dos filtros
      const buildWhere = (
        dateCol: string,
        setorCol?: string,
        nomeCol?: string
      ) => {
        const conditions: string[] = [];
        const params: any[] = [];

        if (inicio) {
          conditions.push(`${dateCol} >= ?`);
          params.push(inicio);
        }

        if (fim) {
          conditions.push(`${dateCol} <= ?`);
          params.push(fim + ' 23:59:59');
        }

        if (setorCol && setor && setor !== 'TODOS') {
          conditions.push(`${setorCol} = ?`);
          params.push(setor);
        }

        if (nomeCol && funcionario && funcionario !== 'TODOS') {
          conditions.push(`${nomeCol} LIKE ?`);
          params.push(`%${funcionario}%`);
        }

        return {
          clause: conditions.length > 0
            ? 'WHERE ' + conditions.join(' AND ')
            : '',
          params,
        };
      };

      // Filtros de entregas
      const {
        clause: whereEntregas,
        params: paramsEntregas,
      } = buildWhere(
        'e.data_entrega',
        'f.setor',
        'f.nome'
      );

      // Filtros de devoluções
      const {
        clause: whereDevolucoes,
        params: paramsDevolucoes,
      } = buildWhere(
        'd.data_devolucao',
        'f.setor',
        'f.nome'
      );

      // Filtros de movimentação de estoque
      const {
        clause: whereEstoque,
        params: paramsEstoque,
      } = buildWhere('m.data_movimentacao');

      // Verifica filtros ativos
      const filtroFuncionarioAtivo =
        funcionario && funcionario !== 'TODOS';

      const filtroSetorAtivo =
        setor && setor !== 'TODOS';

      // Não mostrar movimentações de estoque
      // quando houver filtro de funcionário ou setor
      const ocultarEstoque =
        filtroFuncionarioAtivo || filtroSetorAtivo;

      // Consulta das movimentações
      const queryMovimentacoes = `
        SELECT
          CONCAT('ENT-', LPAD(e.id_entrega, 4, '0')) as id,
          f.nome as funcionario,
          f.matricula as matricula,
          f.setor as setor,
          e.quantidade,
          'Entrega' as acao,
          DATE_FORMAT(e.data_entrega, '%d/%m/%Y %H:%i') as data,
          e.lote
        FROM entrega_epi e
        JOIN funcionario f ON e.id_func = f.id_func
        ${whereEntregas}

        UNION ALL

        SELECT
          CONCAT('DEV-', LPAD(d.id_devolucao, 4, '0')) as id,
          f.nome as funcionario,
          f.matricula as matricula,
          f.setor as setor,
          e.quantidade as quantidade,
          'Devolução' as acao,
          DATE_FORMAT(d.data_devolucao, '%d/%m/%Y %H:%i') as data,
          e.lote
        FROM devolucao_epi d
        JOIN entrega_epi e ON d.id_entrega = e.id_entrega
        JOIN funcionario f ON e.id_func = f.id_func
        ${whereDevolucoes}

        ${
          ocultarEstoque
            ? ''
            : `
        UNION ALL

        SELECT
          CONCAT('EST-', LPAD(m.id_movimentacao, 4, '0')) as id,
          NULL as funcionario,
          NULL as matricula,
          NULL as setor,
          m.quantidade,
          CASE
            WHEN m.tipo = 'entrada' THEN 'Entrada'
            ELSE 'Saída'
          END as acao,
          DATE_FORMAT(m.data_movimentacao, '%d/%m/%Y %H:%i') as data,
          m.lote
        FROM movimentacao_estoque m
        ${whereEstoque}
        `
        }

        ORDER BY data DESC
      `;

      const paramsMovimentacoes = [
        ...paramsEntregas,
        ...paramsDevolucoes,
        ...(ocultarEstoque ? [] : paramsEstoque),
      ];

      const [movRows] = await conn.execute(
        queryMovimentacoes,
        paramsMovimentacoes
      );

      // Resumo de entregas
      const [resumoEntregas] = await conn.execute(
        `SELECT COUNT(*) as total
         FROM entrega_epi e
         JOIN funcionario f ON e.id_func = f.id_func
         ${whereEntregas}`,
        paramsEntregas
      );

      // Resumo de devoluções
      const [resumoDevolucoes] = await conn.execute(
        `SELECT COUNT(*) as total
         FROM devolucao_epi d
         JOIN entrega_epi e ON d.id_entrega = e.id_entrega
         JOIN funcionario f ON e.id_func = f.id_func
         ${whereDevolucoes}`,
        paramsDevolucoes
      );

      // Estoque atual
      const [resumoEstoque] = await conn.execute(
        `SELECT SUM(quantidade_estoque) as total
         FROM epi`
      );

      // Consumo por setor
      const [consumoSetor] = await conn.execute(
        `SELECT
           f.setor as label,
           SUM(e.quantidade) as valor
         FROM entrega_epi e
         JOIN funcionario f ON e.id_func = f.id_func
         ${whereEntregas}
         ${whereEntregas ? 'AND' : 'WHERE'}
           f.setor IS NOT NULL
           AND f.setor != ''
         GROUP BY f.setor
         ORDER BY valor DESC`,
        paramsEntregas
      );

      // Retorno da API
      return NextResponse.json({
        movimentacoes: (movRows as any[]).map(r => ({
          id: r.id,
          funcionario: r.funcionario,
          matricula: r.matricula || null,
          setor: r.setor || null,
          quantidade: Number(r.quantidade),
          acao: r.acao,
          data: r.data,
          lote: r.lote || null,
        })),

        resumo: {
          entregas: (resumoEntregas as any[])[0]?.total || 0,
          devolucoes: (resumoDevolucoes as any[])[0]?.total || 0,
          estoqueAtual: (resumoEstoque as any[])[0]?.total || 0,
          custoEstimado: 'R$ 0,00',
        },

        consumoPorSetor: (consumoSetor as any[]).map(s => ({
          setor: s.label,
          valor: Number(s.valor),
        })),
      });

    } finally {
      conn.release();
    }

  } catch (error) {
    console.error('[RELATORIOS API] Error:', error);

    return NextResponse.json(
      { error: 'Erro ao buscar relatórios' },
      { status: 500 }
    );
  }
}
