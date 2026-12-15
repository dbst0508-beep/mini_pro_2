import {useState} from 'react' // 화면이 기억할 값을 만드는 react 기능
import './App.css' // 현 화면의 스타일 파일

const won =(v)=> (v==null ? '데이터 없음': `${v.toLocaleString('ko-KR')}원`) //금액표시 null이면 "데이터 없음, 숫자면 천 단위 쉼표 + 원 (값 자체는 그대로)"

function ItemCard ({item}){ //항목 하나를 그리는 카드, item = App이 넘겨준 항목 데이터
  const [kind, setKind] = useState('cl')//이 카드가 보고있는 탭, 처음엔 종별 (Cl)
  const rows = item.stats.filter((s)=>s.kind === kind) //지금 탭에 해당하는 통계만 골라냄
  const dates = [...new Set(rows.map((s)=> s.std_date))].join(', ')

  return ( //카드 모양
    <section className='card'> {/*카드 상자, className = Html의 class*/}
      <h2>{item.kor_nm}</h2> {/*항목 이름*/}
      <p>기준일(적용개시일자):{item.adt_fr_dd}</p> {/*항목 기준일*/}
      <div className='tabs'> {/*탭 버튼 묶음 */}
        <button type='button' onClick={()=>setKind('cl')} disabled={kind ==='cl'}>종별</button> {/*누르면 종별로, 이미 종별이면 눌린 상태*/}
        <button type='button' onClick={()=> setKind('sido')} disabled={kind ==='sido'}>지역</button> {/*누르면 지역으로*/}
      </div> {/*탭 끝*/}
      {rows.length === 0 ? (  // 이 탭에 통계가 하나도 없으면
        <p>가격 정보 없음</p>  // 안내만
      ) : (  // 있으면 표
        <>  {/* 빈 묶음 태그: 여러 태그를 하나로 묶기만 함, 화면엔 안 보임 */}
          <table>  {/* 가격 표 */}
            <thead>  {/* 표 머리 */}
              <tr><th>구분</th><th>최소</th><th>최대</th><th>평균</th><th>중간</th></tr>  {/* 제목 줄 */}
            </thead>  {/* 머리 끝 */}
            <tbody>  {/* 표 몸통 */}
              {rows.map((s) => (  // 통계 한 줄마다 표 한 줄
                <tr key={s.group_cd}>  {/* key = 그룹 코드 (한 탭 안에서 겹치지 않음) */}
                  <td>{s.group_nm}</td>  {/* 구분 이름 (예: 서울) */}
                  <td>{won(s.prc_min)}</td>  {/* 최소 */}
                  <td>{won(s.prc_max)}</td>  {/* 최대 */}
                  <td>{won(s.prc_avg)}</td>  {/* 평균 */}
                  <td>{won(s.midd_avg)}</td>  {/* 중간 */}
                </tr>  // 한 줄 끝
              ))}  {/* 반복 끝 */}
            </tbody>  {/* 몸통 끝 */}
          </table>  {/* 표 끝 */}
          <p>통계 기준일: {dates}</p>  {/* 통계가 언제 기준인지 */}
        </>  // 묶음 끝
      )}  {/* 조건 끝 */}
    </section>  // 카드 끝
  )  // 카드 모양 끝
}  // ItemCard 끝
 
function App(){ //화면 전체를 그리는 컴포넌트 (react에서 화면조각 = 함수)
  const [q, setQ] = useState('')// 입력창 글자, 처음엔 빈 글자, setQ로 바꿈
  const [data, setData] = useState(null) //api 응답, 처음엔 null
  const [error, setError] = useState('')//오류 문구 처음엔 없음
  const [loading, setLoading] = useState(false)  // 검색 중인지 기억함,

  async function search(e) { //검색 버튼이나 Enter를 누르면 실행 (async = 기다리는 작업이 있음)
    e.preventDefault()// form의 기본 동작(페이지 새로고침)을 막음
    setError('') // 이전 오류 문구 지우기
    setLoading(true) // 검색 시작: 버튼을 잠그고 '검색 중…' 표시
    try{ //서버가 꺼져있는 등 실패할 수 있는 부분
      const res = await
fetch(`/api/prices/?q=${encodeURIComponent(q)}`) //proxy를 거쳐 장고에 요청, 한글 공백은 주소에 쓸 수 있게 변환
      const body = await res.json() //응답 json을 js객체로
      if(!res.ok) { // 200번대가 아니면(예: 빈 검색어 > 400)
        setError(body.detail || '요청이 잘못되었습니다.')//서버가 준비된 안내 문구 
        setData(null)//이전 결과 지우기
        return // 여기서 종료

      } //오류처리 종료
      setData(body)//응답 저장 > react가 화면을 알아서 재구동
    } catch{ //연결 자체가 안 됐을때 (장고 꺼짐 등)
      setError('서버에 연결할 수 없습니다.') //안내문구
      setData(null) //이전결과 지우기
    } finally {  // 성공하든 실패하든 마지막에 항상 실행됨
      setLoading(false)  // 검색 끝: 버튼 잠금 해제
    } //try 끝


  } // search 끝
return( //화면 모양 (HTML처럼 생긴 JSX)
  <main> {/*본문 영역 */}
    <h1>비급여 진료비 검색</h1> {/*제목 */}
    <form onSubmit={search}> {/*버튼 클릭이나 Enter > search 실행*/}
      <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="예: MRI" />  {/* 입력할 때마다 q에 저장 */}
      <button disabled={loading}>{loading ? '검색 중…' : '검색'}</button> {/*검색 중엔 못 누르고 글자가 '검색 중…'으로 바뀜*/}
    </form> {/*form 끝*/}
    {error && <p>{error}</p>} {/*오류 문구가 있을때만 보여줌*/}
      {data?.message && <p className='notice'>{data.message}</p>}{/* 못 찾았을 때 서버가 준 "데이터에 없음" */}
    {data?.explanation && (  // LLM 설명이 있을 때만 보여 줌 (실패하면 ""라서 상자 자체가 안 나옴)
      <div className="explain">  {/* 설명 상자 */}
        <span className="ai-label">{data.ai_notice}</span>  {/* "AI가 생성한 답변" 라벨 */}
        <p>{data.explanation}</p>  {/* 설명 문장 (숫자 없음, 가격은 아래 표가 보여 줌) */}
      </div>  // 상자 끝
    )}  {/* 조건 끝 */}
    {data?.items.length > 0 && (  // 결과가 1개 이상일 때만 안내를 보여 줌
      <details className="guide">  {/* 누르면 펼쳐지고 접히는 상자 (HTML 기본 기능) */}
        <summary>표 읽는 법</summary>  {/* 접혀 있을 때 보이는 제목 */}
        <ul>  {/* 안내 목록 */}
          <li><b>종별</b>: 병원 종류별로 묶은 가격입니다. 상급종합은 대학병원급 큰 병원입니다.</li>  {/* 종별 탭 설명 */}
          <li><b>지역</b>: 시·도별로 묶은 가격입니다.</li>  {/* 지역 탭 설명 */}
          <li><b>최소·최대</b>: 신고된 가격 중 가장 낮은 값과 가장 높은 값입니다.</li>  {/* 최소, 최대 */}
          <li><b>평균</b>: 가격을 모두 더해 개수로 나눈 값입니다. 아주 비싼 곳이 있으면 함께 올라갑니다.</li>  {/* 평균 */}
          <li><b>중간</b>: 가격을 순서대로 세웠을 때 한가운데 값입니다. 보통 가격에 더 가깝습니다.</li>  {/* 중간값 */}
          <li><b>데이터 없음</b>: 그 묶음에 신고된 가격이 없다는 뜻입니다. 0원이 아닙니다.</li>  {/* null 의미 */}
          <li>같은 항목도 병원마다 가격이 다를 수 있습니다. 정확한 금액은 해당 병원에 확인하세요.</li>  {/* 시세일 뿐이라는 안내 */}
        </ul>  {/* 목록 끝 */}
      </details>  // 상자 끝
    )}  {/* 조건 끝 */}
    {data && data.items.map((item) => (  // 응답이 있으면 항목마다 카드 하나씩
      <ItemCard key={item.npay_cd} item={item} />  // item을 카드에 넘겨줌 (props), key = 항목 코드
    ))}  {/* 반복 끝 */}
    
        {data && <footer>출처: {data.source} · {data.basis}</footer>}  {/* 결과를 보여 줄 때마다 출처와 "병원급 이상 기준" */}
  </main> //본문 끝

) // 화면 모양 끝
} // app 끝
export default App //main.jsx가 이 app을 가져다 화면에 붙임