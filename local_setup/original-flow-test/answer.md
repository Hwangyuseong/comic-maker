```yaml
# 작가 목록이 비어 있어 artist 줄은 쓰지 않음. 13컷(4·5·4컷)으로 나눔.
title: "옥상의 비밀"
pages_wanted: 3
cast: {sora: sora, minho: minho}
main: sora
must_scenes: ["민호가 주머니에서 고양이 사료 캔을 꺼내는 장면"]
locations:
  rooftop: "rooftop, chain-link fence, concrete, blue sky, cloud, school, outdoors, day"
props:
  kitten: {tags: "black cat, kitten", qa: true}
  box: {tags: "cardboard box", qa: false}
  bread: {tags: "melon bread", qa: false}
  can: {tags: "tin can", qa: true}
pages:
  - note: "기 — 점심시간, 소라가 몰래 옥상에 올라와 상자 속 새끼 고양이에게 빵을 가져온다"
    cuts:
      - who: []
        shot: wide
        loc: rooftop
        action: "rooftop, chain-link fence, blue sky, door"
        scene: "An empty school rooftop under a bright blue sky, a metal door slightly open at the stairwell and a chain-link fence around the edge."
        lines:
          - {kind: narration, text: "점심시간, 아무도 안 오는 옥상."}
          - {kind: sfx, text: "끼익", style: rough}
      - who: [sora]
        shot: knee
        angle: low
        loc: rooftop
        action: "tiptoes, looking to the side, holding food"
        props: [bread]
        show: ["The ponytail girl holds a bread roll"]
        scene: "The ponytail girl sneaks across the rooftop on her tiptoes, holding a melon bread to her chest with both hands and glancing sideways with a cautious look."
        lines:
          - {who: sora, kind: whisper, text: "아무도 없지…?"}
      - who: []
        shot: detail
        loc: rooftop
        action: "black cat, kitten, cardboard box, looking up"
        props: [kitten, box]
        show: ["A small black kitten sits inside a cardboard box"]
        scene: "A tiny black kitten peeks out of a worn cardboard box in the shade of the fence, looking up with round eyes."
        lines:
          - {kind: sfx, text: "냐아", style: round}
      - who: [sora]
        shot: face
        angle: high
        bg: simple
        big: true
        action: "sparkling eyes, smile, open mouth, blush"
        scene: "The ponytail girl leans down toward the viewer with sparkling eyes, a wide happy smile and rosy cheeks."
        lines:
          - {who: sora, kind: shout, text: "기다렸지~!"}
  - note: "승·전 — 문 쪽에서 반장 민호가 나타나 소라가 얼어붙고, 상자를 막아서지만 민호가 주머니에서 사료 캔을 꺼낸다"
    cuts:
      - who: [minho]
        shot: full
        angle: low
        loc: rooftop
        action: "standing, hands in pockets, frown"
        scene: "The black-haired boy stands in the open rooftop doorway with his hands in his pockets, looking down with a stern frown."
        lines:
          - {who: minho, text: "거기서 뭐 해."}
      - who: [sora]
        shot: eyes
        angle: tilt
        bg: simple
        fx: focus
        action: "wide-eyed, shocked, sweatdrop"
        scene: "The ponytail girl's wide shocked eyes fill the whole frame in an extreme close-up, a bead of sweat sliding down her temple."
        lines:
          - {who: sora, kind: shout, text: "히익?!"}
      - who: [sora, minho]
        shot: full
        angle: high
        loc: rooftop
        big: true
        action: "outstretched arms, looking at another"
        roles: {sora: "outstretched arms, nervous smile, sweatdrop", minho: "standing, frown, hands in pockets"}
        props: [box]
        scene: "The ponytail girl stands in front of the cardboard box with both arms spread wide to hide it, looking up at the black-haired boy with a nervous smile. The black-haired boy stands a few steps away with his hands in his pockets, looking down at the ponytail girl with a stern frown."
        lines:
          - {who: minho, text: "학교에서 동물 키우면 안 돼."}
          - {who: sora, kind: tremble, text: "봐, 봐줘! 딱 한 번만!"}
      - who: [minho]
        shot: waist
        angle: side
        loc: rooftop
        action: "closed eyes, sigh, looking away"
        scene: "The black-haired boy turns his face to the side with his eyes closed, letting out a long tired sigh."
        lines: []
      - who: [minho]
        shot: hands
        angle: eye
        loc: rooftop
        action: "holding can, reaching out"
        props: [can]
        must: "민호가 주머니에서 고양이 사료 캔을 꺼내는 장면"
        show: ["A hand holds out a small tin can"]
        scene: "The black-haired boy pulls a small tin can out of his jacket pocket and holds it out in his right hand, his face is out of frame."
        lines:
          - {who: minho, text: "빵 말고. 이거 줘."}
          - {kind: sfx, text: "스윽", style: rough}
  - note: "결 — 반장도 몰래 고양이를 챙겨 왔다는 걸 알고, 둘이 같이 먹이를 주며 옥상에 둘만의 비밀이 생긴다"
    cuts:
      - who: [sora]
        shot: face
        angle: eye
        bg: simple
        action: "surprised, open mouth, blush"
        scene: "The ponytail girl stares in surprise with her mouth open and a faint blush, blinking at something just in front of her."
        lines:
          - {who: sora, text: "…너도?!"}
      - who: [sora, minho]
        shot: knee
        angle: high
        loc: rooftop
        action: "squatting, looking down, smile"
        roles: {sora: "squatting, smile, looking down", minho: "squatting, holding can, looking away"}
        props: [kitten, can]
        show: ["A black kitten eats from a tin can between two students"]
        scene: "The ponytail girl squats beside the black kitten with her hands on her knees, smiling happily down at the kitten as it eats. The black-haired boy squats on the other side of the kitten, holding the open tin can low for the kitten with one hand and looking away with a slight blush."
        lines:
          - {kind: sfx, text: "할짝할짝", style: round}
      - who: [minho]
        shot: face
        angle: side
        bg: simple
        action: "blush, looking away, closed mouth"
        scene: "The black-haired boy looks away in profile with a faint blush on his cheek, his mouth pressed into a stiff line."
        lines:
          - {who: minho, text: "반장 봐주는 건 이번뿐이다."}
          - {who: sora, kind: aside, text: "귀 빨개졌다."}
      - who: [sora, minho]
        shot: wide
        angle: high
        loc: rooftop
        big: true
        action: "sitting, smile, blue sky"
        roles: {sora: "sitting, smile, waving", minho: "sitting, smile, closed eyes"}
        props: [kitten]
        show: ["Two students sit on the rooftop with a black kitten between them"]
        scene: "The ponytail girl sits on the rooftop floor with her legs folded, waving one hand at the black kitten with a bright smile. The black-haired boy sits on the rooftop floor with one knee up, leaning back on one hand with his eyes closed and a small calm smile."
        lines:
          - {kind: narration, text: "그날부터, 옥상에 비밀이 하나 생겼다."}
```
