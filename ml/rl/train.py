"""Train MaskablePPO on ClusterEnv (brief 07b). Meant for the lab server.

    uv sync --group ml --group rl
    uv run python -m ml.rl.train data/raw/train --files configs/train_rest.txt --steps 200000 --envs 8

Logs go to runs/rl (TensorBoard); the model is saved to ml/models/rl_cluster.zip.
Evaluation against SA/GA: ml.rl.train --eval prints mean compactness of greedy rollouts.
"""

import argparse
from pathlib import Path

from nesting_core.bench import listFiles

from .env import ClusterEnv

MODEL_PATH = Path(__file__).resolve().parents[1] / "models" / "rl_cluster.zip"


def main(argv=None):
    from sb3_contrib import MaskablePPO
    from sb3_contrib.common.wrappers import ActionMasker
    from stable_baselines3.common.vec_env import SubprocVecEnv

    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    parser.add_argument("--files", default=None)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--steps", type=int, default=200_000)
    parser.add_argument("--envs", type=int, default=4)
    parser.add_argument("--eval", action="store_true")
    args = parser.parse_args(argv)
    files = listFiles(args.path, args.limit, "0/1", args.files)

    def make(seed):
        return lambda: ActionMasker(ClusterEnv(files, seed=seed), lambda env: env.action_masks())

    if args.eval:
        model = MaskablePPO.load(MODEL_PATH)
        env = ClusterEnv(files, seed=123)
        scores = []
        for _ in range(20):
            obs, _ = env.reset()
            done = False
            reward = 0.0
            while not done:
                action, _ = model.predict(obs, action_masks=env.action_masks(), deterministic=True)
                obs, r, done, _, _ = env.step(action)
                reward += r
            scores.append(reward)
        print("mean episode reward", sum(scores) / len(scores))
        return
    vec = SubprocVecEnv([make(i) for i in range(args.envs)])
    model = MaskablePPO("MlpPolicy", vec, verbose=1, tensorboard_log="runs/rl", n_steps=256, batch_size=256)
    model.learn(total_timesteps=args.steps)
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    model.save(MODEL_PATH)
    print("saved", MODEL_PATH)


if __name__ == "__main__":
    main()
