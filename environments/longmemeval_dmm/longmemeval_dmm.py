"""LongMemEval QA over a memory arm's retrieved context, judged with LongMemEval's own prompts.

Rows come from `memtech.dmm.qa build`: the answer prompt already contains the arm's context, so
the taskset only asks and judges. Retrieval quality rides along as metrics.
"""

import json
import re
from pathlib import Path

import verifiers.v1 as vf

# LongMemEval src/evaluation/evaluate_qa.py, verbatim.
_BASE = (
    "I will give you a question, a correct answer, and a response from a model. Please answer yes "
    "if the response contains the correct answer. Otherwise, answer no. If the response is "
    "equivalent to the correct answer or contains all the intermediate steps to get the correct "
    "answer, you should also answer yes. If the response only contains a subset of the "
    "information required by the answer, answer no. "
)
_TAIL = (
    "\n\nQuestion: {question}\n\nCorrect Answer: {answer}\n\nModel Response: {response}"
    "\n\nIs the model response correct? Answer yes or no only."
)
TEMPLATES = {
    "single-session-user": _BASE + _TAIL,
    "single-session-assistant": _BASE + _TAIL,
    "multi-session": _BASE + _TAIL,
    "temporal-reasoning": _BASE
    + "In addition, do not penalize off-by-one errors for the number of days. If the question asks "
    "for the number of days/weeks/months, etc., and the model makes off-by-one errors (e.g., "
    "predicting 19 days when the answer is 18), the model's response is still correct. " + _TAIL,
    "knowledge-update": "I will give you a question, a correct answer, and a response from a "
    "model. Please answer yes if the response contains the correct answer. Otherwise, answer no. "
    "If the response contains some previous information along with an updated answer, the response "
    "should be considered as correct as long as the updated answer is the required answer." + _TAIL,
    "single-session-preference": "I will give you a question, a rubric for desired personalized "
    "response, and a response from a model. Please answer yes if the response satisfies the "
    "desired response. Otherwise, answer no. The model does not need to reflect all the points in "
    "the rubric. The response is correct as long as it recalls and utilizes the user's personal "
    "information correctly.\n\nQuestion: {question}\n\nRubric: {answer}\n\nModel Response: "
    "{response}\n\nIs the model response correct? Answer yes or no only.",
    "abstention": "I will give you an unanswerable question, an explanation, and a response from a "
    "model. Please answer yes if the model correctly identifies the question as unanswerable. The "
    "model could say that the information is incomplete, or some other information is given but "
    "the asked information is not.\n\nQuestion: {question}\n\nExplanation: {answer}\n\nModel "
    "Response: {response}\n\nDoes the model correctly identify the question as unanswerable? "
    "Answer yes or no only.",
}


# BEAM src/prompts.py `unified_llm_judge_base_prompt`, verbatim; scored per rubric item.
BEAM_JUDGE = (Path(__file__).parent / "beam_judge.txt").read_text()
SCORE = re.compile(r'"score"\s*:\s*\[?\s*([01](?:\.\d+)?)')


class BeamItemJudge(vf.Judge[float]):
    def build_messages(self, *, rubric_item: str, response: str) -> str:
        return BEAM_JUDGE.replace("<rubric_item>", rubric_item).replace("<llm_response>", response)

    def parse(self, response: vf.JudgeResponse[float]) -> float:
        m = SCORE.search(response.text)  # the free-text "reason" is not always valid JSON
        if m is None:
            raise ValueError(f"no score in judge reply: {response.text[:200]!r}")
        return float(m.group(1))


class LongMemEvalJudge(vf.Judge[bool]):
    def build_messages(self, *, qtype: str, **fields) -> str:
        self.prompt = TEMPLATES[qtype]
        return super().build_messages(**fields)

    def parse(self, response: vf.JudgeResponse[bool]) -> bool:
        return "yes" in response.text.lower()  # LongMemEval's rule


# LoCoMo is scored as in Jev-Mem (arXiv 2609.23986), with its own code: a continuous 0-1 LLM judge
# for categories 1-4; adversarial questions (5) get full credit iff the answer says "unknown".
_JEVMEM = Path(__file__).resolve().parents[2] / "data" / "vendor" / "jev-mem"
FLOAT = re.compile(r'"score"\s*:\s*([01](?:\.\d+)?)')


def _jevmem():
    import sys

    if str(_JEVMEM) not in sys.path:
        sys.path.insert(0, str(_JEVMEM))
    from memory.answer_formatter import AnswerFormatter
    from memory.llm_judge import ACCURACY_PROMPT, LLMJudge

    return AnswerFormatter(), ACCURACY_PROMPT, LLMJudge()


class LocomoJudge(vf.Judge[float]):
    def build_messages(self, *, question: str, answer: str, response: str) -> vf.Messages:
        _, prompt, _ = _jevmem()
        system = (
            "You are an expert grader that scores answers on a continuous scale from 0.0 to 1.0."
        )
        user = prompt.format(question=question, gold_answer=answer, generated_answer=response)
        return [vf.SystemMessage(content=system), vf.UserMessage(content=user)]

    def parse(self, response: vf.JudgeResponse[float]) -> float:
        m = FLOAT.search(response.text)
        if m is None:
            raise ValueError(f"no score in judge reply: {response.text[:200]!r}")
        return max(0.0, min(1.0, float(m.group(1))))


class QAData(vf.TaskData):
    qid: str
    qtype: str
    abstention: bool
    split: str
    question: str
    answer: str
    context_chars: int
    evidence_sessions_in_context: float | None = None
    evidence_turns_in_context: float | None = None
    n_evidence: int = 0
    rubric: list[str] = []
    category: int = 0  # LoCoMo category
    protocol: str = ""  # LoCoMo: jevmem | clean


class QATaskConfig(vf.TaskConfig):
    judge: vf.JudgeConfig = vf.JudgeConfig(model="openai/gpt-5-mini")
    beam_judge: vf.JudgeConfig = vf.JudgeConfig(model="openai/gpt-4.1-mini")  # BEAM's judge
    locomo_judge: vf.JudgeConfig = vf.JudgeConfig(model="openai/gpt-4o-mini")  # Jev-Mem's judge


class QATask(vf.Task[QAData, vf.State, QATaskConfig]):
    @vf.reward
    async def correct(self, trace: vf.Trace) -> float:
        d = self.data
        if d.protocol:  # LoCoMo, scored with Jev-Mem's code
            fmt, _, rule = _jevmem()
            answer = fmt.extract_answer(trace.last_reply or "", d.question)
            if d.protocol == "jevmem":
                answer = fmt.validate_adversarial_answer(d.question, answer, d.category)
            if d.category == 5:
                return float(rule._is_unanswerable(answer))
            result = await LocomoJudge(self.config.locomo_judge).evaluate(
                trace=trace, question=d.question, answer=d.answer, response=answer
            )
            return result.parsed
        if d.rubric:  # BEAM: mean of per-item 0 / 0.5 / 1 scores
            judge = BeamItemJudge(self.config.beam_judge)
            scores = [
                (
                    await judge.evaluate(trace=trace, rubric_item=item, response=trace.last_reply)
                ).parsed
                for item in d.rubric
            ]
            return sum(scores) / len(scores)
        result = await LongMemEvalJudge(self.config.judge).evaluate(
            trace=trace,
            qtype="abstention" if d.abstention else d.qtype,
            question=d.question,
            answer=d.answer,
            response=trace.last_reply,
        )
        return float(result.parsed)

    @vf.metric
    async def evidence_sessions_in_context(self) -> float:
        v = self.data.evidence_sessions_in_context
        return -1.0 if v is None else v

    @vf.metric
    async def context_chars(self) -> float:
        return float(self.data.context_chars)


class QATasksetConfig(vf.TasksetConfig):
    tasks_file: str = ""
    """A `memtech.dmm.qa build` output (jsonl)."""
    split: str = "test"
    """dev | test | all"""
    task: QATaskConfig = QATaskConfig()


class LongMemEvalDMM(vf.Taskset[QATask, QATasksetConfig]):
    def load(self) -> list[QATask]:
        if not self.config.tasks_file:
            raise ValueError("set --taskset.tasks-file to a memtech.dmm.qa build output")
        rows = [json.loads(line) for line in Path(self.config.tasks_file).read_text().splitlines()]
        tasks = []
        for i, r in enumerate(rows):
            if self.config.split != "all" and r["split"] != self.config.split:
                continue
            tasks.append(QATask(QAData(idx=i, **r), self.config.task))
        return tasks


__all__ = ["LongMemEvalDMM"]
