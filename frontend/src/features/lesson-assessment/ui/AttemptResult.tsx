import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import type { AssessmentResult } from '../model/types';

import { resultLabel } from '../model/assessment-state';

export function AttemptResult({ result }: { result: AssessmentResult }) {
  const failed = result.status === 'error' || result.is_passed === false;
  return (
    <article
      role="status"
      className={`lesson-agent-result tw:min-w-0 tw:wrap-anywhere tw:rounded-[16px] tw:border tw:border-solid tw:p-[18px] tw:bg-(--surface) tw:text-(--heading) ${failed ? 'is-failed tw:border-rose-700/50 tw:dark:border-rose-300/50' : result.is_passed ? 'is-passed tw:border-emerald-700/50 tw:dark:border-emerald-300/50' : 'tw:border-(--line)'}`}
    >
      <div className="tw:flex tw:flex-wrap tw:items-center tw:justify-between tw:gap-[10px]">
        <strong className="tw:text-[18px]">{resultLabel(result)}</strong>
        {result.score != null && (
          <span className="tw:font-semibold tw:tabular-nums">
            Баллы: {result.score}
          </span>
        )}
      </div>
      {result.ai_feedback && (
        <div className="lesson-agent-feedback tw:mt-[10px] tw:text-(--text) tw:leading-[1.6] tw:[&_*]:max-w-full tw:[&_pre]:overflow-auto tw:[&_table]:block tw:[&_table]:overflow-auto tw:[&>:first-child]:mt-0 tw:[&>:last-child]:mb-0">
          <ReactMarkdown remarkPlugins={[remarkGfm]}>
            {result.ai_feedback}
          </ReactMarkdown>
        </div>
      )}
    </article>
  );
}
