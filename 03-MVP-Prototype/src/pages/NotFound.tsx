import { useNavigate } from 'react-router-dom';
import { SearchX } from 'lucide-react';
import { Button, EmptyState, PageHeader } from '../components/ui';

export function NotFoundPage({ title = 'Page not found', body = 'This link may be out of date.' }: { title?: string; body?: string }) {
  const nav = useNavigate();
  return (
    <div>
      <PageHeader title={title} back="/" />
      <EmptyState icon={SearchX} title={title} body={body} action={<Button onClick={() => nav('/')}>Go to Home</Button>} />
    </div>
  );
}
