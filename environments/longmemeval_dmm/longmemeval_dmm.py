"""LongMemEval QA over a memory arm's retrieved context, judged with LongMemEval's own prompts.

Rows come from `memtech.dmm.qa build`: the answer prompt already contains the arm's context, so
the taskset only asks and judges. Retrieval quality rides along as metrics.
"""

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


class LongMemEvalJudge(vf.Judge[bool]):
    def build_messages(self, *, qtype: str, **fields) -> str:
        self.prompt = TEMPLATES[qtype]
        return super().build_messages(**fields)

    def parse(self, response: vf.JudgeResponse[bool]) -> bool:
        return "yes" in response.text.lower()  # LongMemEval's rule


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


class QATaskConfig(vf.TaskConfig):
    judge: vf.JudgeConfig = vf.JudgeConfig(model="openai/gpt-5-mini")


class QATask(vf.Task[QAData, vf.State, QATaskConfig]):
    @vf.reward
    async def correct(self, trace: vf.Trace) -> float:
        d = self.data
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
        import json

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
