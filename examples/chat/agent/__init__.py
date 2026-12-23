"""The chat agent: Pydantic AI + Pydantic AI Harness + OpenRouter. Nothing here imports tuitela.

  config   model, folder, instructions, permission modes
  build    builds the Agent with the harness capabilities
  bridge   requests from the agent to a person (permission, question), through a queue and futures
  team     the sub-agents and the news of their work
  background  commands left running: look at them, stop them
  mail     conversations that write to each other
  stream   runs one question and delivers events and requests as messages
  models   list of OpenRouter models
  store    prompt history and conversations on disk
"""
