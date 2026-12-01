import type { LanguageModel } from "ai";

/**
 * Claude models from Opus 4.7 onward (and the Claude 5 generation) fix their
 * own sampling and reject `temperature`, `top_p` and `top_k` with a 400.
 * Matches first-party ids and gateway slugs such as `anthropic/claude-opus-5-5`.
 */
const FIXED_SAMPLING_MODEL = /claude-(?:fable|mythos)\b|claude-(?:opus|sonnet|haiku)-(?:[5-9]|4-[7-9])\b/;

function modelIdOf(model: LanguageModel): string {
  if (typeof model === "string") return model;
  const id = (model as { modelId?: unknown }).modelId;
  return typeof id === "string" ? id : "";
}

/**
 * The temperature to send for `model`: the requested value where the model
 * accepts sampling parameters, otherwise undefined so the request omits it.
 */
export function temperatureFor(model: LanguageModel, temperature: number): number | undefined {
  return FIXED_SAMPLING_MODEL.test(modelIdOf(model)) ? undefined : temperature;
}
