import { AssistantRuntimeProvider, useExternalStoreRuntime } from '@assistant-ui/react'
import { ChatThread } from './components/ChatThread'
import { Sidebar } from './components/Sidebar'
import { convertMessage, useRagChat } from './state/useRagChat'

// Runtime assistant-ui z własnym magazynem wiadomości (ExternalStore):
// historię trzyma backend, a każda wiadomość niesie własne dane (źródła, etap, błąd).
export default function App() {
  const chat = useRagChat()
  const runtime = useExternalStoreRuntime({
    messages: chat.messages,
    convertMessage,
    isRunning: chat.isRunning,
    isLoading: chat.isLoading,
    isSendDisabled: chat.isSendDisabled,
    onNew: chat.onNew,
    onCancel: chat.onCancel,
  })

  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <div className="flex h-full">
        <Sidebar chat={chat} />
        <ChatThread chat={chat} />
      </div>
    </AssistantRuntimeProvider>
  )
}
