# Overall score is calculated in code, not by the LLM

The LLM originally returned an overall score alongside the category scores, so the two could disagree and nobody could explain the gap. The LLM now scores only the rubric categories, and our code derives the overall score from fixed weights stored under a rubric version. This makes scores explainable, testable without paid API calls, and comparable over time.

## Consequences

- Changing a category or weight means a new rubric version. Trends must not mix versions.
- Interviews scored before rubric version 1 are marked legacy and left out of trends.
