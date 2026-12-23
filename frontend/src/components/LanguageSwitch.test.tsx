import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useTranslation } from 'react-i18next';
import { beforeEach, describe, expect, it } from 'vitest';
import { useUiStore } from '../stores/ui';
import { renderWithApp } from '../test/render';
import { LanguageSwitch } from './LanguageSwitch';

function Title() {
  const { t } = useTranslation();
  return <h1>{t('nav.map')}</h1>;
}

describe('LanguageSwitch', () => {
  beforeEach(() => useUiStore.getState().setLanguage('ka'));

  it('starts in Georgian', () => {
    renderWithApp(<LanguageSwitch />);
    expect(screen.getByRole('button', { name: 'ka' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('button', { name: 'en' })).toHaveAttribute('aria-pressed', 'false');
    expect(document.documentElement.lang).toBe('ka');
  });

  it('switches every text to English and back', async () => {
    const user = userEvent.setup();
    renderWithApp(
      <>
        <Title />
        <LanguageSwitch />
      </>,
    );
    expect(screen.getByRole('heading')).toHaveTextContent('რუკა');

    await user.click(screen.getByRole('button', { name: 'en' }));
    expect(screen.getByRole('heading')).toHaveTextContent('Map');
    expect(screen.getByRole('button', { name: 'en' })).toHaveAttribute('aria-pressed', 'true');
    expect(document.documentElement.lang).toBe('en');
    expect(screen.getByRole('group')).toHaveAccessibleName('Language');

    await user.click(screen.getByRole('button', { name: 'ka' }));
    expect(screen.getByRole('heading')).toHaveTextContent('რუკა');
  });

  it('is reachable with the keyboard', async () => {
    const user = userEvent.setup();
    renderWithApp(<LanguageSwitch />);
    await user.tab();
    await user.tab();
    expect(screen.getByRole('button', { name: 'en' })).toHaveFocus();
    await user.keyboard('{Enter}');
    expect(useUiStore.getState().language).toBe('en');
  });
});
