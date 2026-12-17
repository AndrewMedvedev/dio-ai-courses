export type CourseManagementItem = {
  id: string;
  label: string;
  current?: boolean;
} & (
  { onSelect: () => void; href?: never } | { href: string; onSelect?: never }
);

const icons: Record<string, string> = {
  overview: 'M12 5C8 2 3 3 3 3v16s5-1 9 2c4-3 9-2 9-2V3s-5-1-9 2Zm0 0v16',
  editor: 'm4 16 12-12 4 4L8 20H4Zm10-10 4 4',
  contents: 'M5 4h14v16H5ZM8 8h8M8 12h8M8 16h5',
  bank: 'M3 3h7v7H3Zm11 0h7v7h-7ZM3 14h7v7H3Zm11 0h7v7h-7Z',
  works: 'M6 3h9l3 3v15H6ZM9 10h6M9 14h6M9 18h4',
  settings: 'M4 6h16M4 12h16M4 18h16M7 4v4M16 10v4M10 16v4',
  metrics: 'M4 20V10m8 10V4m8 16v-7',
  invite:
    'M9 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM3 22v-3a6 6 0 0 1 12 0v3M19 7v8m-4-4h8',
};

export function CourseManagementNav({
  items,
}: {
  items: CourseManagementItem[];
}) {
  return (
    <nav
      aria-label="Управление курсом"
      className="course-management-nav tw:flex tw:flex-col tw:gap-[6px]"
    >
      {items.map((item) => {
        const className = `tw:flex tw:min-h-[52px] tw:items-center tw:gap-[12px] tw:rounded-[12px] tw:border tw:border-solid tw:border-transparent tw:bg-transparent tw:px-[14px] tw:py-[12px] tw:text-left tw:text-[16px] tw:leading-[1.5] tw:font-semibold tw:[font-family:inherit] tw:text-(--text) tw:no-underline tw:cursor-pointer tw:aria-[current=page]:bg-(--navigation-active) tw:aria-[current=page]:border-(--navigation-active-border) tw:hover:bg-(--surface) tw:focus-visible:outline-2 tw:focus-visible:outline-offset-2 tw:focus-visible:outline-(--eyebrow)`;
        const content = (
          <>
            <svg
              width="20"
              height="20"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.5"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
              className="tw:shrink-0"
            >
              <path d={icons[item.id] || icons.bank} />
            </svg>
            <span>{item.label}</span>
          </>
        );
        return item.href ? (
          <a
            key={item.id}
            href={item.href}
            aria-current={item.current ? 'page' : undefined}
            className={className}
          >
            {content}
          </a>
        ) : (
          <button
            key={item.id}
            type="button"
            onClick={item.onSelect}
            aria-current={item.current ? 'page' : undefined}
            className={className}
          >
            {content}
          </button>
        );
      })}
    </nav>
  );
}
