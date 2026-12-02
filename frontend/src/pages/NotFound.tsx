import { LinkButton } from '@/components/ui/Button';
import { useDocumentTitle } from '@/lib/hooks';

export default function NotFound() {
  useDocumentTitle('Page not found');
  return (
    <div className="container-page py-20 sm:py-28">
      <h1 className="font-serif text-title-sm font-normal text-ink sm:text-title">Page not found</h1>
      <p className="mt-3 max-w-md text-body text-secondary">Error 404. The link may be old or mistyped, and every event is one click away on the home page</p>
      <LinkButton to="/" className="mt-8">Browse events</LinkButton>
    </div>
  );
}
