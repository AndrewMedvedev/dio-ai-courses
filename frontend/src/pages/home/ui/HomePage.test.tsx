import assert from 'node:assert/strict';
import { test } from 'node:test';
import { act, create, type ReactTestInstance } from 'react-test-renderer';
import { MemoryRouter } from 'react-router-dom';
import { HomePage } from './HomePage';

const text = (node: ReactTestInstance) =>
  node.children.filter((child) => typeof child === 'string').join('');
const click = (node: ReactTestInstance) => (node.props.onClick as () => void)();

void test('home examples switch together, wrap and allow direct selection', () => {
  let page: ReturnType<typeof create>;
  act(() => {
    page = create(
      <MemoryRouter>
        <HomePage openCreator={() => {}} openCourses={() => {}} />
      </MemoryRouter>,
    );
  });
  const root = page!.root;
  const next = root.findByProps({ 'aria-label': 'Следующий пример' });
  act(() => {
    click(next);
  });
  assert.equal(text(root.findAllByType('h3')[0]), 'Начните с разговора');
  assert.match(
    root.findByProps({
      alt: 'Пример чата создания курса: помощник уточняет цель обучения',
    }).props.src as string,
    /^data:image\/png/,
  );
  act(() => {
    click(next);
  });
  assert.equal(text(root.findAllByType('h3')[0]), 'Соберите из материалов');
  act(() => {
    click(next);
  });
  assert.equal(text(root.findAllByType('h3')[0]), 'Учитесь в своём темпе');
  act(() => {
    click(root.findByProps({ 'aria-label': 'Предыдущий пример' }));
  });
  assert.equal(text(root.findAllByType('h3')[0]), 'Соберите из материалов');
  act(() => {
    click(root.findByProps({ 'aria-label': 'Начните с разговора' }));
  });
  assert.equal(
    root.findByProps({ 'aria-label': 'Начните с разговора' }).props[
      'aria-pressed'
    ],
    true,
  );
  act(() => {
    page!.unmount();
  });
});

void test('home actions keep existing permission gates and callbacks', () => {
  let courses = 0,
    creator = 0;
  let page: ReturnType<typeof create>;
  act(() => {
    page = create(
      <MemoryRouter>
        <HomePage
          openCreator={() => creator++}
          openCourses={() => courses++}
          canReadCourse
          canCreateCourse
        />
      </MemoryRouter>,
    );
  });
  const button = (label: string) =>
    page!.root.findAllByType('button').find((b) => text(b) === label)!;
  act(() => {
    click(button('Посмотреть курс'));
    click(button('Создать свой'));
  });
  assert.equal(courses, 1);
  assert.equal(creator, 1);
  act(() => {
    page!.update(
      <MemoryRouter>
        <HomePage openCreator={() => creator++} openCourses={() => courses++} />
      </MemoryRouter>,
    );
  });
  assert.equal(button('Создать свой'), undefined);
  assert.equal(button('Посмотреть курс'), undefined);
  assert.equal(page!.root.findByType('a').props.href, '/login');
  act(() => {
    page!.unmount();
  });
});
