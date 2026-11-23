"""O agente do chat: Pydantic AI + Pydantic AI Harness + OpenRouter. Nada aqui importa o tela.

  config   modelo, pasta, instruções, modos de permissão
  build    monta o Agent com as capacidades do harness
  bridge   pedidos do agente para uma pessoa (permissão, pergunta), por fila e futures
  stream   roda uma pergunta e entrega eventos e pedidos como mensagens
  models   lista de modelos do OpenRouter
  store    histórico de prompts e conversas em disco
"""
