import type { LanguageModel } from "ai";

/**
 * Reasoning models fix their own sampling and reject or ignore `temperature`:
 * - Claude from Opus 4.7 onward and the Claude 5 generation (400 on sampling params);
 * - OpenAI's o-series, GPT-5 and later, and Codex models;
 * - DeepSeek V4 and Flash, whose thinking mode fixes sampling for tool calls.
 * Matches first-party ids and gateway slugs such as `anthropic/claude-opus-5-5`.
 */
const FIXED_SAMPLING_MODEL = new RegExp(
  [
    String.raw`claude-(?:fable|mythos)\b`,
    String.raw`claude-(?:opus|sonnet|haiku)-(?:[5-9]|4-[7-9])\b`,
    String.raw`(?:^|/)o[1-9](?:-|$)`,
    String.raw`(?:^|/)gpt-(?:[5-9]|\d{2})`,
    String.raw`codex`,
    String.raw`deepseek-(?:v4|flash|reasoner)`,
  ].join("|"),
);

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
