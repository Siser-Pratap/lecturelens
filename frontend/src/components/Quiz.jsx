import { useCallback, useEffect, useRef, useState } from "react";
import { getQuiz } from "../api";
import { TimestampButton } from "../timestamps";
import { ErrorBox, Loading } from "./Status";

const LETTERS = ["A", "B", "C", "D"];

function ReviewLink({ question, onSeek }) {
  if (!question.timestamp) return null;
  return (
    <span className="inline-flex items-center gap-1 text-slate-500">
      Review at <TimestampButton label={question.timestamp} seconds={question.start_time} onSeek={onSeek} />
    </span>
  );
}

function optionClass(answered, isCorrect, isChosen) {
  const base = "flex w-full items-start gap-3 rounded-lg border px-4 py-3 text-left text-sm transition";
  if (!answered) {
    return `${base} border-slate-200 bg-white hover:border-indigo-300 hover:bg-indigo-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500`;
  }
  if (isCorrect) return `${base} border-green-300 bg-green-50 text-green-900`;
  if (isChosen) return `${base} border-red-300 bg-red-50 text-red-900`;
  return `${base} border-slate-200 bg-white text-slate-400`;
}

function Question({ question, number, total, chosen, onChoose, onNext, isLast, onSeek }) {
  const answered = chosen !== null;
  const correct = chosen === question.answer_index;

  return (
    <div>
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
        Question {number} of {total}
      </p>
      <h3 className="mt-2 text-base font-semibold text-slate-900">{question.question}</h3>

      <div className="mt-4 space-y-2">
        {question.options.map((option, i) => (
          <button
            key={i}
            type="button"
            disabled={answered}
            onClick={() => onChoose(i)}
            className={optionClass(answered, i === question.answer_index, i === chosen)}
          >
            <span className="mt-px font-mono text-xs font-semibold">{LETTERS[i]}</span>
            <span>{option}</span>
          </button>
        ))}
      </div>

      {answered && (
        <div className={`mt-4 rounded-lg p-4 text-sm ${correct ? "bg-green-50 text-green-900" : "bg-amber-50 text-amber-900"}`}>
          <p className="font-semibold">{correct ? "Correct!" : `Not quite. The answer is ${LETTERS[question.answer_index]}.`}</p>
          {question.explanation && <p className="mt-1">{question.explanation}</p>}
          <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
            <ReviewLink question={question} onSeek={onSeek} />
            <button
              type="button"
              onClick={onNext}
              className="ml-auto rounded-md bg-indigo-600 px-4 py-2 font-semibold text-white hover:bg-indigo-500"
            >
              {isLast ? "See results" : "Next question"}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function Results({ questions, answers, onRetake, onNewQuiz, onSeek }) {
  const score = questions.filter((q, i) => answers[i] === q.answer_index).length;
  const percent = Math.round((score / questions.length) * 100);
  const missed = questions.map((q, i) => ({ q, i })).filter(({ q, i }) => answers[i] !== q.answer_index);
  const message = percent >= 80 ? "Great work!" : percent >= 50 ? "Good effort." : "Worth another look at the lecture.";

  return (
    <div>
      <div className="rounded-xl bg-indigo-50 p-6 text-center">
        <p className="text-sm font-medium text-indigo-700">Your score</p>
        <p className="mt-1 text-4xl font-bold text-indigo-900">
          {score}/{questions.length}
        </p>
        <p className="mt-1 text-sm text-indigo-700">
          {percent}% · {message}
        </p>
      </div>

      {missed.length > 0 && (
        <div className="mt-6">
          <h3 className="text-sm font-semibold text-slate-900">Review what you missed</h3>
          <ul className="mt-3 space-y-3">
            {missed.map(({ q, i }) => (
              <li key={i} className="rounded-lg border border-slate-200 p-3 text-sm">
                <p className="font-medium text-slate-800">{q.question}</p>
                <p className="mt-1 text-green-800">Answer: {q.options[q.answer_index]}</p>
                <div className="mt-2 text-xs">
                  <ReviewLink question={q} onSeek={onSeek} />
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="mt-6 flex gap-2">
        <button type="button" onClick={onRetake} className="flex-1 rounded-md bg-white px-4 py-2 text-sm font-semibold text-slate-700 ring-1 ring-slate-300 hover:bg-slate-50">
          Retake quiz
        </button>
        <button type="button" onClick={onNewQuiz} className="flex-1 rounded-md bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-500">
          New questions
        </button>
      </div>
    </div>
  );
}

export default function Quiz({ videoId, active, onSeek }) {
  const [state, setState] = useState({ status: "idle" });
  const [answers, setAnswers] = useState([]);
  const [current, setCurrent] = useState(0);
  const requestRef = useRef(0); // only the latest request may update the screen
  const startedRef = useRef(false);

  const load = useCallback(() => {
    const id = ++requestRef.current;
    setState({ status: "loading" });
    getQuiz(videoId)
      .then((data) => {
        if (id !== requestRef.current) return;
        setState({ status: "done", questions: data.questions });
        setAnswers(data.questions.map(() => null));
        setCurrent(0);
      })
      .catch((err) => id === requestRef.current && setState({ status: "error", message: err.message }));
  }, [videoId]);

  // Build the quiz the first time the tab is opened (once, even under StrictMode's double effects)
  useEffect(() => {
    if (active && !startedRef.current) {
      startedRef.current = true;
      load();
    }
  }, [active, load]);

  if (state.status === "idle" || state.status === "loading") {
    return <Loading title="Writing quiz questions…" hint="This takes about 5 seconds." />;
  }
  if (state.status === "error") return <ErrorBox message={state.message} onRetry={load} />;

  const { questions } = state;
  const finished = current >= questions.length;
  const progress = ((finished ? questions.length : current) / questions.length) * 100;

  return (
    <div>
      <div className="mb-5 h-1.5 overflow-hidden rounded-full bg-slate-100" aria-hidden="true">
        <div className="h-full rounded-full bg-indigo-500 transition-all" style={{ width: `${progress}%` }} />
      </div>

      {finished ? (
        <Results
          questions={questions}
          answers={answers}
          onSeek={onSeek}
          onRetake={() => {
            setAnswers(questions.map(() => null));
            setCurrent(0);
          }}
          onNewQuiz={load}
        />
      ) : (
        <Question
          key={current}
          question={questions[current]}
          number={current + 1}
          total={questions.length}
          chosen={answers[current]}
          onChoose={(i) => setAnswers((prev) => prev.map((a, idx) => (idx === current ? i : a)))}
          onNext={() => setCurrent((c) => c + 1)}
          isLast={current === questions.length - 1}
          onSeek={onSeek}
        />
      )}
    </div>
  );
}
