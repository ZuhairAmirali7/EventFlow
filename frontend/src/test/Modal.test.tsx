import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import { Modal } from '@/components/ui/Modal';

describe('Modal', () => {
  it('traps focus and closes on Escape', async () => {
    const onClose = vi.fn();
    render(<Modal open onClose={onClose} title="Confirm"><button>First</button><button>Last</button></Modal>);
    const user = userEvent.setup();
    expect(screen.getByRole('dialog', { name: 'Confirm' })).toBeInTheDocument();
    const close = screen.getByRole('button', { name: 'Close dialog' });
    expect(close).toHaveFocus();
    await user.tab(); await user.tab(); await user.tab();
    expect(close).toHaveFocus(); // wrapped around
    await user.keyboard('{Escape}');
    expect(onClose).toHaveBeenCalled();
  });
});
