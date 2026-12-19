export const primaryActionClass =
  'btn btn-solid tw:inline-flex tw:min-h-[46px] tw:max-w-full tw:cursor-pointer tw:items-center tw:justify-center tw:rounded-full tw:border tw:border-solid tw:border-(--cta) tw:bg-(--cta) tw:px-[20px] tw:py-[12px] tw:text-[0.96rem] tw:leading-[1.45] tw:font-bold tw:tracking-[0.01em] tw:text-(--text-solid) tw:no-underline tw:hover:opacity-85 tw:focus-visible:outline-2 tw:focus-visible:outline-offset-2 tw:focus-visible:outline-(--ink-accent) tw:disabled:cursor-wait tw:disabled:opacity-55';
export const courseActionClass =
  'btn btn-outline tw:flex-[0_1_auto] tw:max-w-[100%] tw:min-w-[0] tw:whitespace-normal tw:inline-flex tw:items-center tw:justify-center tw:rounded-[999px] tw:p-[12px_20px] tw:border-solid tw:border-[rgba(var(--accent-rgb),_0.78)] tw:font-[700] tw:tracking-[0.01em] tw:text-(--ink-accent) tw:text-[0.96rem] tw:leading-[1.45] tw:[text-decoration:none] tw:[border-width:1px] tw:[transition:transform_0.18s_ease,_background_0.18s_ease] tw:[background:rgba(var(--accent-rgb),_0.14)] tw:[backdrop-filter:blur(24px)_saturate(145%)] tw:[-webkit-backdrop-filter:blur(24px)_saturate(145%)] tw:[box-shadow:var(--glass-inset),_0_8px_18px_rgba(79,_67,_48,_0.06)] tw:hover:[transform:translateY(-1px)]';

export const formLabel =
  'tw:grid tw:min-w-0 tw:gap-[7px] tw:text-[15px] tw:font-semibold tw:leading-[1.4] tw:text-(--heading)';
export const formControl =
  'tw:box-border tw:w-full tw:min-w-0 tw:min-h-[46px] tw:rounded-[12px] tw:border tw:border-solid tw:border-(--line-strong) tw:bg-(--bg) tw:text-(--heading) tw:px-[14px] tw:py-[11px] tw:text-[16px] tw:leading-[1.4] tw:font-medium tw:[font-family:inherit] tw:hover:border-(--ink-accent) tw:focus-visible:outline-2 tw:focus-visible:outline-offset-2 tw:focus-visible:outline-(--ink-accent) tw:disabled:cursor-not-allowed tw:disabled:opacity-65 tw:resize-y';
export const formSelect =
  formControl +
  ' tw:appearance-none tw:cursor-pointer tw:pr-[40px]! tw:[background-image:linear-gradient(45deg,transparent_50%,currentColor_50%),linear-gradient(135deg,currentColor_50%,transparent_50%)] tw:[background-position:calc(100%_-_19px)_center,calc(100%_-_14px)_center] tw:[background-size:5px_5px] tw:bg-no-repeat tw:forced-colors:appearance-auto';
export const secondaryActionClass =
  courseActionClass +
  ' tw:cursor-pointer tw:disabled:opacity-55 tw:disabled:cursor-not-allowed tw:focus-visible:outline-2 tw:focus-visible:outline-offset-2 tw:focus-visible:outline-(--ink-accent)';
