import React from 'react';
import { Link } from 'react-router-dom';
import { Empty } from '../components/ui';

export default function NotFoundPage() {
  return (
    <div className="max-w-xl mx-auto mt-16">
      <Empty title="Page not found">
        The page you requested does not exist. <Link to="/" className="text-indigo-400 underline">Go to the dashboard</Link>.
      </Empty>
    </div>
  );
}
