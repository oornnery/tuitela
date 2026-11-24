"""The chat agent: Pydantic AI + Pydantic AI Harness + OpenRouter. Nothing here imports tuitela.

  config   model, folder, instructions, permission modes
  build    builds the Agent with the harness capabilities
  bridge   requests from the agent to a person (permission, question), through a queue and futures
  stream   runs one question and delivers events and requests as messages
  models   list of OpenRouter models
  store    prompt history and conversations on disk
"""
