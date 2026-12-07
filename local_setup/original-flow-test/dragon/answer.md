```yaml
# 작가 목록이 비어 있어 artist 줄은 쓰지 않음. 실감은 용암 빛·불꽃·먼지 같은 배경 태그로 냄. 14컷(4·5·5컷).
title: "붉은 용의 둥지"
pages_wanted: 3
cast: {kael: kael, selin: selin}
main: kael
must_tags: [fire, dragon]
must_scenes: ["기사가 방패로 용의 불길을 막는 장면"]
locations:
  gate: "ruins, stone stairs, cliff, mountain, cloud, sunset, smoke, outdoors"
  lair: "cave, lava, rock, smoke, embers, fire, glowing, gold coin, treasure, indoors"
props:
  dragon: {tags: "dragon, red scales, horns, dragon wings", qa: true}
  sword: {tags: "sword", qa: false}
  shield: {tags: "silver shield", qa: true}
  staff: {tags: "wooden staff", qa: false}
pages:
  - note: "기 — 토벌대 중 둘만 남은 기사와 마법사가 용의 둥지에 들어서고, 잠든 용이 눈을 뜬다"
    cuts:
      - who: []
        shot: wide
        loc: gate
        action: "ruins, cliff, sunset, smoke"
        scene: "Ancient stone ruins on a steep cliff at sunset, thick smoke rising from a dark cave mouth at the top of the broken stairs."
        lines:
          - {kind: narration, text: "토벌대 열두 명 중, 남은 건 둘."}
      - who: [kael, selin]
        shot: full
        angle: low
        loc: gate
        action: "standing, serious"
        roles: {kael: "holding sword, serious", selin: "serious, looking at another"}
        props: [sword]
        scene: "The blonde knight stands on the top step with his sword lowered in his right hand, staring ahead at the cave mouth with a grim face. The white-haired mage stands one step below the blonde knight, looking up at the blonde knight with a tense, determined face."
        lines:
          - {who: kael, text: "여기가 마지막이다."}
          - {who: selin, text: "알아. 끝내자."}
      - who: []
        shot: wide
        loc: lair
        action: "dragon, sleeping, lava, treasure, cave"
        props: [dragon]
        show: ["A huge red dragon sleeps curled on a pile of gold"]
        scene: "A huge red dragon sleeps curled on a mountain of gold coins in a vast cave, rivers of glowing lava lighting the rock walls."
        lines:
          - {kind: narration, text: "화룡의 둥지."}
          - {kind: sfx, text: "그르르…", style: heavy}
      - who: []
        shot: detail
        loc: lair
        big: true
        action: "dragon, yellow eyes, slit pupils, glowing eyes, close-up"
        props: [dragon]
        show: ["A glowing yellow dragon eye with a slit pupil is open"]
        scene: "An extreme close-up of the red dragon's huge eye snapping open, a glowing yellow iris with a thin black slit pupil among red scales."
        lines:
          - {kind: sfx, text: "번뜩", style: hard, size: l}
  - note: "승 — 깨어난 용이 불을 뿜고, 카엘이 방패로 막고 셀린이 방벽을 치지만 오래 버티지 못한다"
    cuts:
      - who: []
        shot: wide
        loc: lair
        action: "dragon, breathing fire, spread wings, fire"
        props: [dragon]
        show: ["The red dragon breathes a stream of fire"]
        scene: "The red dragon rears up on its hind legs with its wings spread wide, breathing a huge torrent of fire across the cave."
        lines:
          - {kind: sfx, text: "콰아아아", style: hard, size: xl}
      - who: [kael]
        shot: knee
        angle: low
        loc: lair
        fx: focus
        action: "standing, holding shield, clenched teeth"
        props: [shield]
        must: "기사가 방패로 용의 불길을 막는 장면"
        show: ["The knight holds up a silver shield against fire"]
        scene: "The blonde knight braces his legs and holds a silver shield up in front of his face with both arms, gritting his teeth as fire splashes around the shield's edges."
        lines:
          - {who: kael, kind: shout, text: "뒤로 빠져!"}
      - who: [selin]
        shot: waist
        angle: tilt
        loc: lair
        action: "holding staff, magic circle, determined, open mouth"
        props: [staff]
        scene: "The white-haired mage thrusts a wooden staff forward with her right hand, a glowing blue magic circle spreading in front of the staff as she shouts with fierce eyes."
        lines:
          - {who: selin, kind: shout, text: "방벽 전개!"}
          - {kind: sfx, text: "파앗", style: hard}
      - who: [kael, selin]
        shot: full
        angle: high
        loc: lair
        big: true
        action: "magic circle, fire, glowing"
        roles: {kael: "kneeling, panting, sweat", selin: "standing, holding staff, clenched teeth"}
        props: [staff]
        scene: "The blonde knight kneels on one knee behind the glowing barrier, panting hard with sweat running down his face. The white-haired mage stands beside the blonde knight with the wooden staff held out toward the fire, gritting her teeth as the glowing blue barrier splits the flames around them."
        lines:
          - {who: selin, kind: tremble, text: "오래는… 못 버텨!"}
      - who: [kael]
        shot: eyes
        angle: eye
        bg: simple
        action: "determined, serious, blue eyes"
        scene: "The blonde knight's narrowed blue eyes fill the whole frame in an extreme close-up, cold and focused, a streak of soot across his brow."
        lines:
          - {who: kael, kind: aside, text: "…틈이다."}
  - note: "전·결 — 불길이 멎는 틈에 셀린의 얼음 마법이 용을 묶고, 카엘이 뛰어올라 검을 꽂아 용이 쓰러진다"
    cuts:
      - who: [selin]
        shot: knee
        angle: low
        loc: lair
        action: "holding staff, ice, magic, shouting"
        props: [staff]
        scene: "The white-haired mage swings the wooden staff overhead with both hands as jagged spears of blue ice burst up from the ground in front of her, shouting with her hair whipping back."
        lines:
          - {who: selin, kind: shout, text: "얼어붙어라!"}
          - {kind: sfx, text: "쩌저정", style: hard}
      - who: [kael]
        shot: full
        angle: low
        loc: lair
        pop: true
        fx: speed_v
        action: "jumping, holding sword, sword raised, shouting"
        props: [sword, dragon]
        scene: "The blonde knight leaps high into the air toward the red dragon with his sword raised above his head in both hands, his torn cape flying behind him as he shouts."
        lines:
          - {who: kael, kind: shout, text: "하아앗!!"}
      - who: []
        shot: detail
        loc: lair
        action: "sword, dragon, red scales, sparks, impaled"
        props: [sword, dragon]
        show: ["A sword is stabbed deep into red dragon scales"]
        scene: "A close-up of a silver sword driven deep between the red dragon's chest scales, bright sparks and cracks of ice spraying out around the blade."
        lines:
          - {kind: sfx, text: "콰직", style: hard, size: xl}
      - who: []
        shot: wide
        loc: lair
        action: "dragon, lying, dust cloud, smoke, embers"
        props: [dragon]
        show: ["The red dragon has collapsed on the ground"]
        scene: "The red dragon collapses onto the cave floor in a huge cloud of dust and ash, its wings crumpled and its eyes closed."
        lines:
          - {kind: sfx, text: "쿠구구궁", style: heavy, size: l}
      - who: [kael, selin]
        shot: wide
        angle: high
        loc: lair
        big: true
        action: "sitting, smile, light rays, embers"
        roles: {kael: "sitting, closed eyes, smile", selin: "sitting, smile, looking at another"}
        props: [dragon]
        show: ["Two people sit on the ground in front of a fallen dragon"]
        scene: "The blonde knight sits slumped against a rock in front of the fallen red dragon, his head tilted back with his eyes closed and a tired smile. The white-haired mage sits on the ground beside the blonde knight with her legs stretched out, looking at the blonde knight with an exhausted, relieved smile."
        lines:
          - {who: selin, text: "…살았다, 우리."}
          - {kind: narration, text: "그날, 둘은 살아 돌아왔다."}
```
