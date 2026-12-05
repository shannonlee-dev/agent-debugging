"""도구 3개의 입력 타입, 출력 타입, 오류 코드. 오류는 예외가 아니라 {"error": 코드}로 돌려준다."""

OPS = ('sum', 'mean', 'diff', 'ratio', 'pct_change')

CONTRACTS = {
    'search_docs': dict(
        inputs={'query': 'str', 'k': 'int (설정값)'},
        output='list[{chunk_id: str, score: float, text: str}] 점수 내림차순 상위 k개',
        errors={'EMPTY_QUERY': 'query가 빈 문자열'}),
    'query_table': dict(
        inputs={'filters': 'dict[열, 값 또는 값 목록] (값이 같거나 목록 중 하나와 같은 행)', 'columns': 'list[str] (생략하면 전체 열)'},
        output='list[{row_id: str, <요청 열>: str}]',
        errors={'UNKNOWN_COLUMN': '표에 없는 열', 'NO_ROWS': '조건에 맞는 행 없음'}),
    'calculate': dict(
        inputs={'op': '|'.join(OPS), 'values': 'list[number]'},
        output='{value: float, op: str, inputs: list[number]}',
        errors={'UNKNOWN_OP': '지원하지 않는 op', 'DIVIDE_BY_ZERO': '0으로 나누기',
                'BAD_VALUES': '숫자가 아닌 값 또는 개수 오류'}),
}

TOOLS = [
    {'type': 'function', 'function': {
        'name': 'search_docs',
        'description': '서민·청년 금융 지원 정책 기사에서 질문과 관련된 청크를 찾는다.',
        'parameters': {'type': 'object', 'required': ['query'],
                       'properties': {'query': {'type': 'string', 'description': '검색어'}}}}},
    {'type': 'function', 'function': {
        'name': 'query_table',
        'description': ('서민금융진흥원 미소금융 연간 대출실적 표에서 filters와 값이 같은 행을 반환한다. '
                        '열: dimension(연령대 또는 성별), group(20대, 30대, 40대, 50대, 60대, 70대, 남성, 여성 중 하나), '
                        'year(2010~2025), amount(지원 금액, 억원), count(지원 건수, 건), mean_amount(건당 평균 금액, 만원). '
                        'filters의 값은 하나 또는 목록이며, 목록이면 그중 하나와 같은 행을 모두 돌려준다.'),
        'parameters': {'type': 'object', 'required': ['filters'],
                       'properties': {'filters': {'type': 'object', 'description': '예: {"year": 2019, "group": ["40대", "50대"]}'},
                                      'columns': {'type': 'array', 'items': {'type': 'string'}}}}}},
    {'type': 'function', 'function': {
        'name': 'calculate',
        'description': ('values를 계산한다. diff=첫째-둘째("A에서 B를 빼면"은 [A, B]), ratio=첫째/둘째, '
                        'pct_change=(둘째-첫째)/첫째*100([이전, 이후]), sum, mean.'),
        'parameters': {'type': 'object', 'required': ['op', 'values'],
                       'properties': {'op': {'type': 'string', 'enum': list(OPS)},
                                      'values': {'type': 'array', 'items': {'type': 'number'}}}}}},
]
