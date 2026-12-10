import Shell from '../../components/app/Shell';

export const metadata = {
  title: 'Workspace — EntangleBio',
};

export default function AppLayout({ children }) {
  return <Shell>{children}</Shell>;
}
