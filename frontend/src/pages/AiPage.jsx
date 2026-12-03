import AiCoach from '../components/AiCoach.jsx'
import { PageHeader, TabBar } from '../components/Common.jsx'

// 기록을 고르지 않고 AI 코치 도우미에게 묻는 화면 (지표 뜻, 피로·투구 수, 부담이 가는 부위 등)
// 특정 기록에 대해 물으려면 결과 화면 아래의 'AI 코치 도우미에게 물어보기'를 써요.
export default function AiPage() {
  return (
    <main className="page page-with-tabs">
      <PageHeader title="AI 코치 도우미" subtitle="정답 대신 살펴볼 방향을 알려 줘요" backTo="/" />
      <AiCoach startOpen />
      <p className="muted small">
        특정 기록에 대해 묻고 싶으면 그 기록의 결과 화면 아래에서 물어보세요. 기록의 지표와 지난번 대비 변화를 함께 보고 답해요.
      </p>
      <TabBar />
    </main>
  )
}
