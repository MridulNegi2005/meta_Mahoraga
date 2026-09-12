---
title: Mahoraga - Adaptive Combat RL Environment
emoji: ⚔️
colorFrom: red
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
---
# Mahoraga — Adaptive Combat Reinforcement Learning Environment

Mahoraga is a turn-based combat environment. A small language model learns to change its resistances
against an enemy that attacks its weak points. The team built the project in a 36-hour hackathon and
reached the national in-person final.

Live demo: https://huggingface.co/spaces/MridulNegi2005/Project-Mahoraga

Mahoraga is a two-person project:
- Mridul Negi built the FastAPI backend, the React dashboard, the container build, and most of the
  training pipeline.
- Atishay Jain ([@Atishay9828](https://github.com/Atishay9828)) built the reinforcement-learning
  environment, the curriculum enemy, and the reward function.

## Overview
- The agent is a Qwen2.5-3B model. LoRA fine-tuning adapts the model.
- The model reads the combat state and selects actions to change its resistances.
- A web dashboard shows each fight with animated health and resistance bars.

## Components

### Combat environment
- A Gymnasium wrapper provides the environment interface.
- A curriculum enemy raises the difficulty in three phases.
- In the final phase, the enemy targets the weakest resistance of the agent.

### Training pipeline
- The pipeline uses reward-weighted supervised fine-tuning with Unsloth and TRL.
- Each iteration runs episodes, scores them with a shaped reward, and keeps the best trajectories.
- The pipeline adds scripted expert trajectories and then fine-tunes the model.
- Note: the method is reward-weighted rejection-sampling SFT. It is not policy-gradient reinforcement
  learning.

### Backend
- FastAPI exposes `reset`, `step`, `health`, and `model-status` endpoints.
- Each reset creates an isolated encounter. Send its `encounter_id` and `revision` with each step.
- The CPU deployment runs Qwen2.5-3B Q4_K_M with the trained Mahoraga LoRA adapter through llama.cpp.
- The model process listens only on loopback. Missing, busy, or failed inference falls back to rules; each turn reports its actual `policy`.
- `/api/model-status` reports whether the trained model is loaded and the last inference time.

### Dashboard
- A React and Framer Motion interface plays each fight with animated bars and sprites.

### Tests
- The project includes 33 unit tests for the environment mechanics and the reward logic.

## Deployment
- A multi-stage Docker build compiles the frontend in a Node stage and serves it from a Python
  runtime.
- The container runs as a non-root user on Hugging Face Spaces.
- Run one API worker: encounters are kept in memory and expire after one idle hour or a restart.
- `/api/health` reports the API version; `/api/model-status` reports the active policy and whether weights exist.
- GitHub and Hugging Face are separate repositories. A GitHub push alone does not update the Space.
- The Docker build compiles llama.cpp b10930 and downloads the base model at a pinned revision with a checksum check.
- Before a local Docker build, download `models/mahoraga-lora-f16.gguf` from the Space into `models/`. Model binaries are kept out of GitHub. Their checksums and conversion provenance are in `models/manifest.json`.
- CPU model inference warms up in the background. With one model slot, concurrent requests can use the reported rule-based fallback.
- Set `MAHORAGA_POLICY=rules` to disable model decisions. Optional Transformers/GPU packages remain available with `--build-arg INSTALL_LLM=true`; set `MAHORAGA_LLM_BACKEND=transformers` to use that loader.
- Optional `CORS_ORIGINS` accepts comma-separated frontend origins. The bundled frontend uses the same origin.

## Technology
- Python, FastAPI
- LoRA (Unsloth, peft, bitsandbytes), TRL
- Gymnasium
- React, Framer Motion
- Docker, Hugging Face Spaces

## Installation

1. Clone the repository.
   ```bash
   git clone https://github.com/MridulNegi2005/Mahoraga
   cd Mahoraga
   ```
2. Build and run the container.
   ```bash
   docker build -t mahoraga .
   docker run -p 7860:7860 mahoraga
   ```
3. To run only the backend, install the dependencies and start the server.
   ```bash
   pip install -r requirements.txt
   uvicorn api:app --reload
   ```

Run the API regression checks with:
```bash
pip install -r requirements-test.txt
python -m unittest discover -s tests -p test_api.py -v
python -m unittest discover -s tests -p test_cpu_model.py -v
```
