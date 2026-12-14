() => {
  const paths = [...document.querySelectorAll('.opblock-summary-path')].map(
    el => (el.getAttribute('data-path') || el.textContent || '').replace(/\s+/g, '')
  );
  return {
    groups: document.querySelectorAll('.opblock-tag').length,
    operations: document.querySelectorAll('.opblock').length,
    auth: paths.filter(path => path.includes('/auth/')),
    loading: Boolean(document.querySelector('.loading-container .loading'))
  };
}
