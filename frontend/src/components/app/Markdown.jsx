'use client';

import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

// Answers are Markdown (bold, lists, tables, code). Rendered like a chat app does it; raw HTML in the
// text is never rendered, and links always open in a new tab.
const C = {
  p: ({ node, ...p }) => <p className="my-3 leading-[1.75] first:mt-0 last:mb-0" {...p} />,
  strong: ({ node, ...p }) => <strong className="font-semibold text-ink" {...p} />,
  em: ({ node, ...p }) => <em className="italic" {...p} />,
  h1: ({ node, ...p }) => <h3 className="mb-2 mt-6 font-serif text-[1.45rem] leading-tight first:mt-0" {...p} />,
  h2: ({ node, ...p }) => <h3 className="mb-2 mt-6 font-serif text-[1.3rem] leading-tight first:mt-0" {...p} />,
  h3: ({ node, ...p }) => <h4 className="mb-1.5 mt-5 text-[15.5px] font-semibold first:mt-0" {...p} />,
  h4: ({ node, ...p }) => <h4 className="mb-1.5 mt-4 text-[15px] font-semibold first:mt-0" {...p} />,
  ul: ({ node, ...p }) => <ul className="my-3 list-disc space-y-1.5 pl-6 marker:text-taupe" {...p} />,
  ol: ({ node, ...p }) => <ol className="my-3 list-decimal space-y-1.5 pl-6 marker:text-taupe" {...p} />,
  li: ({ node, ...p }) => <li className="pl-1 leading-[1.7]" {...p} />,
  a: ({ node, ...p }) => <a className="underline decoration-ink/30 underline-offset-2 hover:decoration-ink" target="_blank" rel="noreferrer" {...p} />,
  blockquote: ({ node, ...p }) => <blockquote className="my-3 border-l-2 border-ink/20 pl-4 text-ink/75" {...p} />,
  hr: () => <hr className="my-5 border-ink/10" />,
  table: ({ node, ...p }) => (
    <div className="my-4 overflow-x-auto rounded-xl border border-ink/10">
      <table className="w-full border-collapse text-left text-[14px]" {...p} />
    </div>
  ),
  thead: ({ node, ...p }) => <thead className="bg-sand/60" {...p} />,
  th: ({ node, ...p }) => <th className="whitespace-nowrap border-b border-ink/10 px-3.5 py-2.5 font-medium" {...p} />,
  td: ({ node, ...p }) => <td className="border-b border-ink/[0.06] px-3.5 py-2.5 align-top [tr:last-child_&]:border-0" {...p} />,
  code: ({ node, className, children, ...p }) =>
    /language-/.test(className || '') ? <code className={className} {...p}>{children}</code> : <code className="rounded-md bg-sand/80 px-1.5 py-0.5 font-mono text-[0.86em]" {...p}>{children}</code>,
  pre: ({ node, ...p }) => <pre className="my-4 overflow-x-auto rounded-xl bg-ink p-4 font-mono text-[13px] leading-relaxed text-paper" {...p} />,
};

export function Markdown({ children }) {
  return (
    <div className="text-[15.5px] text-ink/90">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={C}>{children || ''}</ReactMarkdown>
    </div>
  );
}
