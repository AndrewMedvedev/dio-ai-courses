import type {
  ButtonHTMLAttributes,
  ReactNode,
  SelectHTMLAttributes,
} from 'react';

export const panel =
  'tw:rounded-[20px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--panel-bg) tw:p-[28px] tw:max-760:p-[20px]';
export const field =
  'tw:box-border tw:w-full tw:min-w-0 tw:min-h-[54px] tw:rounded-[12px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--canvas-bg) tw:p-[14px_16px] tw:text-[17px] tw:text-(--text) tw:[font-family:inherit] tw:focus-visible:outline-2 tw:focus-visible:outline-offset-2 tw:focus-visible:outline-(--eyebrow)';
export function Button({
  primary,
  children,
  className = '',
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { primary?: boolean }) {
  return (
    <button
      type="button"
      className={`tw:inline-flex tw:min-h-[50px] tw:items-center tw:justify-center tw:gap-[10px] tw:rounded-full tw:border tw:border-solid tw:p-[12px_24px] tw:text-[16px] tw:font-semibold tw:cursor-pointer tw:focus-visible:outline-2 tw:focus-visible:outline-offset-4 tw:focus-visible:outline-(--eyebrow) tw:disabled:opacity-40 tw:disabled:cursor-not-allowed ${primary ? 'tw:bg-(--cta) tw:border-(--cta) tw:text-(--text-solid)' : 'tw:bg-(--surface) tw:border-(--line) tw:text-(--text)'} ${className}`}
      {...props}
    >
      {children}
    </button>
  );
}
export function Field({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <label className="tw:flex tw:min-w-0 tw:flex-col tw:gap-[8px] tw:text-[16px] tw:text-(--muted)">
      {label}
      {children}
    </label>
  );
}
export function Select({
  label,
  children,
  ...props
}: SelectHTMLAttributes<HTMLSelectElement> & { label: string }) {
  return (
    <Field label={label}>
      <select className={field} {...props}>
        {children}
      </select>
    </Field>
  );
}
export function Notice({
  children,
  warning = false,
}: {
  children: ReactNode;
  warning?: boolean;
}) {
  return (
    <div
      className={`tw:rounded-[14px] tw:border tw:border-solid tw:p-[16px_20px] tw:text-[16px] tw:leading-[1.65] ${warning ? 'tw:border-[#b1873b] tw:bg-[#eee3c7] tw:text-[#66480c] tw:dark:bg-[#3e3522] tw:dark:text-[#efd59b]' : 'tw:border-(--line) tw:bg-(--surface) tw:text-(--muted)'}`}
    >
      {children}
    </div>
  );
}
export function Badge({
  children,
  tone = 'default',
}: {
  children: ReactNode;
  tone?: 'green' | 'purple' | 'default';
}) {
  return (
    <span
      className={`tw:inline-flex tw:rounded-[7px] tw:p-[5px_9px] tw:text-[14px] tw:font-medium ${tone === 'green' ? 'tw:bg-[#d9eadc] tw:text-[#235b38] tw:dark:bg-[#244c38] tw:dark:text-[#a0dfb8]' : tone === 'purple' ? 'tw:bg-[#e3d6e5] tw:text-[#694d6a] tw:dark:bg-[#4b3b4e] tw:dark:text-[#e5cee6]' : 'tw:bg-(--surface) tw:text-(--muted)'}`}
    >
      {children}
    </span>
  );
}
export function Heading({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children?: ReactNode;
}) {
  return (
    <header className="tw:mb-[28px] tw:flex tw:flex-wrap tw:items-start tw:justify-between tw:gap-[20px]">
      <div>
        <h1 className="tw:mb-[12px] tw:text-[36px] tw:leading-[1.3]">
          {title}
        </h1>
        <p className="tw:m-0 tw:max-w-[760px] tw:text-[17px] tw:leading-[1.7] tw:text-(--muted)">
          {description}
        </p>
      </div>
      {children}
    </header>
  );
}
export function Empty({
  title,
  children,
}: {
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className={`${panel} tw:py-[56px] tw:text-center`}>
      <h2 className="tw:mb-[16px] tw:text-[26px]">{title}</h2>
      <p className="tw:text-(--muted)">
        Попробуйте изменить фильтры или поисковый запрос.
      </p>
      {children}
    </div>
  );
}
export function Pagination({
  page,
  total,
  size,
  onPage,
}: {
  page: number;
  total: number;
  size: number;
  onPage: (page: number) => void;
}) {
  const count = Math.max(1, Math.ceil(total / size));
  return (
    <footer className="tw:mt-[16px] tw:flex tw:flex-wrap tw:items-center tw:justify-between tw:gap-[16px] tw:text-[15px] tw:text-(--muted)">
      <span>
        {total
          ? `${(page - 1) * size + 1}–${Math.min(page * size, total)} из ${total}`
          : 'Нет записей'}
      </span>
      <div className="tw:flex tw:gap-[8px]">
        <Button disabled={page <= 1} onClick={() => onPage(page - 1)}>
          Назад
        </Button>
        <Button disabled={page >= count} onClick={() => onPage(page + 1)}>
          Вперёд
        </Button>
      </div>
    </footer>
  );
}
