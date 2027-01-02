"""Budget calculations independent of transport."""
from dataclasses import dataclass

class BudgetExceeded(RuntimeError):
    pass

def estimate_tokens(text: str) -> int:
    # Conservative fallback for multilingual content. Exact usage is reconciled after inference.
    return max(1, len(text.encode("utf-8")) // 3 + 1)

@dataclass(frozen=True)
class BudgetLimits:
    max_prompt_tokens: int = 6144
    max_completion_tokens: int = 2048
    max_tokens_per_task: int = 8192
    max_iterations: int = 5
    max_tool_calls: int = 5
    max_duration_seconds: int = 120

    @classmethod
    def from_row(cls, row):
        return cls(**{k: getattr(row, k) for k in cls.__dataclass_fields__}) if row else cls()

def reserve_generation(task, limits, prompt, *, elapsed=0, measured=None):
    if task.iterations >= limits.max_iterations:
        raise BudgetExceeded("Maximum iterations exceeded")
    if task.elapsed_seconds + elapsed >= limits.max_duration_seconds:
        raise BudgetExceeded("Maximum duration exceeded")
    estimated = estimate_tokens(prompt) if measured is None else measured
    if estimated <= 0:
        raise BudgetExceeded('Invalid token count')
    remaining = limits.max_tokens_per_task - task.cumulative_prompt_tokens - task.cumulative_completion_tokens - task.reserved_tokens
    if estimated > limits.max_prompt_tokens or remaining <= estimated:
        raise BudgetExceeded("Prompt or cumulative token budget exceeded")
    output = min(limits.max_completion_tokens, remaining - estimated)
    task.reserved_tokens += estimated + output
    task.iterations += 1
    return estimated, output
