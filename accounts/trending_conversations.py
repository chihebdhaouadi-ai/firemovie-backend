"""What the demo accounts of seed_trending_conversations say.

The subjects come from public discussions about films. Every
line is written for the app: nobody's comment or username is copied.

ACCOUNTS: username | bio (the script adds "Demo account." to it).
POSTS: each starts with "## tag | film | reaction, spoiler or - | author | title".
The next line is the body; a poll then has "? option" lines. "- Name: text" is a
comment and "  - Name: text" a reply to the comment above it.
The other posts are in accounts/trending_posts_text/*.txt (see accounts/trending_posts.py).
"""

ACCOUNTS = '''
IrisComics | Comics first, films second, opinions always 💥
MarvelMarc | Seen every post-credits scene. Yes, all of them.
PeterP2099 | Animation is cinema. Spider-people forever 🕸️
GothamGus | Clay, bats and sad villains. Gotham resident since 1989.
LunaKnight | Here for the villains 😈
Theo88 | Big sci-fi on the biggest screen I can find.
ArrakisAna | The spice must flow 🏜️ IMAX or nothing.
NolanNerd | I will explain the timeline. Nobody asked.
Ripley79 | In space, no one can hear me reviewing films 👽
StarmanSam | Slow sci-fi and long silences.
SalmaReads | I read the book before the trailer drops 📚
PageToScreen | The book was better. Sometimes the film was too.
District12Dee | Mockingjay pin on every jacket 🔥
FinnickLives | He is fine. He is at the beach. Do not argue.
ChapterElla | Thrillers in one sitting, films in one row.
FelixAfterDark | Horror after midnight, coffee after that.
NightmareNell | I say I am not scared. I am always scared 😱
JasonsMask13 | Slashers, sequels and terrible decisions.
CoralineC | Never trust a small door 🚪
KingCarrie76 | Read Stephen King far too young. No regrets.
JuneKaiju | Monsters, miniatures and sound design 🦖
MothraMia | Mothra deserved better 🦋
TokyoTaro | Godzilla since the VHS days.
BigLizardBen | If the monster is big, I am there.
KaiCombo | Fight choreography nerd 🥋
KeanuBelieves | One more film. Then one more. Whoa.
HadoukenHana | Player two since 1994 🎮
DhalsimDev | Yoga fire, clean code.
SaveRoomSid | I hoard ammo and never use it.
LeonRuns98 | First day on the job, every day.
BruceLeeroy73 | Kung fu classics on repeat 🐉
NoraMatinee | Weekday matinees and classic adaptations.
Rosebud41 | It was the sled. Sorry.
MissHepburn | Black and white films, colourful opinions 🎩
PacinoKid | Hoo-ah. Crime films and loud acting.
DeNiroFan76 | You talkin' to me? Good, I like talking about films.
TravisTaxi | Late shows, rainy streets, seventies cinema 🚕
AudreyAtDawn | Romance, croissants and old Hollywood.
CapraClara | I cry at every bell that rings 🔔
KubrickStare | One-point perspective and no blinking.
Amir24fps | Here to argue about endings.
TildaForever | Strange films for strange evenings ✨
HitchcockHugo | The bomb is under the table. Keep talking.
ScorseseSofia | Absolutely cinema 🙌
GerwigGirl | Coming-of-age films at any age.
ThirdActTom | Good films lose me in the last twenty minutes.
WesPalette | Symmetry, pastels and sad dads 🎨
DenisDisciple | Slow, loud and enormous, please.
PopcornPaul | Large popcorn, small attention span 🍿
BackRowBella | Best seat in the house, best takes too.
'''

POSTS = '''
## question | doomsday | spoiler | IrisComics | Did Doom snap, or was that the plan?
People say Doom goes off out of nowhere. I think he let his enemies do the work while he studied every one of them 🧠 Which version did you see?
- MarvelMarc: Out of nowhere, sorry 😅 He is calm, calm, calm, then suddenly the whole film is on fire 🔥
  - IrisComics: @MarvelMarc he is not calm, he is taking NOTES 📝 Count how often he only watches.
  - MarvelMarc: Taking notes is not a character arc 😭
  - LunaKnight: It is when you are Doom 😈
- ThirdActTom: He got worse gradually... offscreen 💀 That is my whole problem with it.
  - PopcornPaul: "Offscreen" is doing so much work in that sentence 😂
  - IrisComics: Okay, that one hurts because it is fair.
- GothamGus: He got thrown out of a window. I would also reconsider my mood 🪟
  - MarvelMarc: Thor did that, right?
  - GothamGus: No! Steve did! Did we watch the same film?? 😂
  - KeanuBelieves: Whoever did it, that was the moment. Doom forgives nothing 😤
- NolanNerd: The plan was always the plan. He needed them tired and he needed to know their moves. Rewatch the first hour 🍿
  - Amir24fps: If I need a rewatch to feel the turn, the turn did not work.
  - NolanNerd: Or you were on your phone 👀
  - Amir24fps: I was in ROW C, there was no escape 😂

## discussion | doomsday | - | KaiCombo | Hawkeye is the one Doom should worry about 🏹
You can prepare for gods and variants. You cannot prepare for one patient person with exactly the right arrow.
- LunaKnight: "I am Doom." *hears a bowstring* "I am doomed." 😂
  - KaiCombo: This is the whole film in two lines 👏
  - PopcornPaul: Somebody give this comment an Oscar 🏆
- MarvelMarc: Doom would have a file on him. Doom has a file on everybody 📁
  - KaiCombo: And the file says "archer, ignore". That is how he loses 🎯
  - MarvelMarc: He respects preparation too much to ignore a man with a trick arrow for everything.
  - BackRowBella: A trick arrow for everything INCLUDING Doom. You just argued against yourself 😭
- PeterP2099: Counterpoint: Doom simply stands slightly to the left ⬅️
  - KaiCombo: Clint already aimed slightly to the left 😌
- IrisComics: Small heroes beating big planners is the best thing comics do. I am with Kai 💜

## discussion | doomsday | - | PeterP2099 | Hawkeye killing Thor in What If does not count
Yellowjacket made his fingers slip. Clint never decided to shoot. Stop using it as proof that he beats gods 🙅
- MarvelMarc: It was still HIS arrow and it still killed Thor 🤷
  - PeterP2099: If I push your elbow, did you spill the coffee? ☕
  - MarvelMarc: My coffee, my hand, my mess. Yes 😂
- GothamGus: And Thor was mortal there. No hammer, no powers. A bad fall could have done it 😬
  - LunaKnight: For the record he was still Thor 😅
  - GothamGus: A Thor who was a normal human being, Luna!! 😭
  - LunaKnight: A normal human being named Thor. I win ✅
- KaiCombo: So the great Hawkeye feat is a shot he did not take, at a Thor who was not really Thor.
  - PeterP2099: Finally, somebody reads the evidence 🧐
  - KaiCombo: I still think he beats Doom though 🏹😌

## review | doomsday | blew_mind | LunaKnight | Doom looks at Steve like he stepped in something
Every scene they share is pure disgust and it is glorious 😂 No speech needed. The whole performance is in how he refuses to be impressed. The film is messy, but this villain is worth the ticket on his own.
- MissHepburn: Silent-film acting inside a superhero film. I was delighted 🎩
  - LunaKnight: Exactly! You could mute it and still know who he despises 😂
- ThirdActTom: Great villain, crowded film. He needed twenty more minutes and six fewer cameos.
  - MarvelMarc: Which cameo would you cut? Careful now 👀
  - ThirdActTom: All of them, Marc. ALL of them.
  - MarvelMarc: Blocked and reported 😂
- PopcornPaul: My whole row was laughing at his face in that one scene. You know the one 💀
- ScorseseSofia: I came to be difficult about it and had fun. Do not tell anyone 🤫

## poll | doomsday | - | MarvelMarc | -
Who gives Doom the most trouble? 💥
? Hawkeye, obviously
? Steve
? Thor
? His own ego
- LunaKnight: His own ego and it is not close 😂
  - MarvelMarc: The strongest being in the multiverse, honestly.

## review | dune3 | blew_mind | Theo88 | Pattinson is not there to kill Paul
He is there to break him, and that is much scarier than an assassin 😳 The threat works from the inside, on what Paul believes about himself. The film is at its best when it lets that happen quietly.
- DenisDisciple: THIS. The quietest scenes were the loudest ones 🙌
  - Theo88: The silence in my IMAX was unreal. Nobody touched their popcorn.
  - PopcornPaul: I did and I am sorry 🍿😔
- ThirdActTom: Loved the idea, wanted more of it. He disappears just when it gets interesting.
  - ArrakisAna: He does not disappear, he is in Paul's head for the rest of the film!! That is the point 🧠
  - ThirdActTom: Then Paul's head needed more screen time 😂
  - DenisDisciple: It is a film about dread, Tom. You are supposed to miss him.
- SalmaReads: The trilogy needed a villain who does not want to win a duel. Paul always wins duels ⚔️
- TildaForever: Strange, soft and terrifying. My favourite kind of man in a film ✨

## question | dune3 | spoiler | SalmaReads | Can you still cheer for Paul?
Half my row was ready to follow him to paradise 🗿 The story is a warning about doing exactly that. Is the warning clear enough?
- ArrakisAna: LISAN AL GAIB 🗿🗿 I mean... yes, a very serious warning 😇
  - SalmaReads: Ana, you are the problem the book was written about 😂
  - ArrakisAna: And I would do it again. The music told me to 🎶
- StarmanSam: They were betrayed. Every single one of them. How is that not clear?
  - Theo88: Because it looks incredible while it happens. The images are on Paul's side.
  - StarmanSam: That is how it works in real life too. It always looks incredible at the start.
  - Theo88: ...okay, that got me 😶
- PageToScreen: The book is colder about him. The film cannot resist one more hero shot.
  - DenisDisciple: The hero shot IS the trap 🪤
  - PageToScreen: You cannot call every flaw a trap, my friend 😂
- KubrickStare: If you leave comfortable, you missed it. If you leave excited, it worked on you 👁️

## discussion | dune3 | - | BackRowBella | Actors spoiling their own films: funny or annoying?
Pattinson let a big Dune detail slip while promoting it 🙈 I laughed. My sister has not forgiven him.
- PopcornPaul: He has been spending too much time with Tom 😂
  - MarvelMarc: Tom Holland somewhere: "Glad it's not me this time" 😅
- ThirdActTom: Annoying. One job! You have ONE job! 😤
  - BackRowBella: His job is acting, Tom. The secret is somebody else's job 😂
  - ThirdActTom: Then hire that somebody and put them next to him 🎤
- SalmaReads: The book came out in 1969. The statute of limitations has passed 📚
  - ArrakisAna: Not everybody has read it 😭
  - SalmaReads: They have had more than fifty years 😌
  - ArrakisAna: I was not alive for most of those, Salma!!
- HitchcockHugo: Hitchcock begged people not to give endings away. We used to be a society 🎬

## poll | dune3 | - | DenisDisciple | -
The three Dune films, which one is the best? 🏜️
? Part One
? Part Two
? Part Three
- Theo88: Part Two and I am ready to fight about it ⚔️
  - ArrakisAna: Part Three. Meet me in the desert at dawn 🌅
  - StarmanSam: Part One, for the silence. You are both too loud 🤫

## discussion | reaping | spoiler | District12Dee | Maysilee could have won 😭
Two careers AND a gamemaker. She was not playing with anybody. Without the gamemaker, I think she goes all the way.
- SalmaReads: And then what? Snow uses her twin sister against her forever. Winning would have been worse 💔
  - District12Dee: I know and I hate that you are right 😭
  - ChapterElla: He would have used the twin as a double too. The man had no bottom.
  - PageToScreen: Which is why Drusilla rooting for her in the book is so sinister 😬
- FinnickLives: Haymitch would never have let himself win over her. They would both have refused and burned it all down 🔥
  - Amir24fps: Romantic, but the arena does not care who refuses.
  - FinnickLives: Katniss and Peeta would like a word 🫐
  - Amir24fps: ...I walked into that one 😂
- ThirdActTom: Hot take: she loses anyway. Her temper gets her killed in the last three.
  - District12Dee: Her temper is what got her that far!! 😤
  - ThirdActTom: Both can be true, Dee.
- GerwigGirl: Maysilee and Haymitch as mentors who team up against the Capitol. I need that film 🥹

## discussion | reaping | spoiler | SalmaReads | Would Lenore Dove have survived if Haymitch died?
No victor, no example to make. But could she have stayed quiet? 🕊️
- District12Dee: Never. If he dies, she has no reason left to be careful 💔
  - SalmaReads: She learned to be careful, though! Arrested at twelve, then nothing until the reaping. That is discipline.
  - District12Dee: That is discipline WITH something to lose.
  - ChapterElla: Exactly. Take him away and she walks straight at the peacekeepers 😔
- PageToScreen: I disagree with everybody. She gets colder, not louder. A patient Lenore Dove is the scariest rebel in Panem 🥶
  - SalmaReads: Thank you!! Somebody else sees it 🙌
  - FinnickLives: And who protects the Covey while she plots? They are the first people Snow would visit.
  - PageToScreen: That is the best argument against me so far. Annoying 😂
- Amir24fps: She was always going to be a tragedy. The only question is which chapter.

## review | reaping | shocked | NoraMatinee | Glenn Close makes Drusilla unbearable 👏
The way she looks around a room makes you want to leave it. All that pulled, taped skin and she still gets every bit of vanity and panic across. The slap got a real gasp at my screening 😳
- NightmareNell: She scared me more than most horror films this year 😱
  - FelixAfterDark: It is a creature performance and nobody is calling it one!
- WesPalette: Tape and elastic, not a rubber mask. That is why it moves so horribly well 🎨
  - NoraMatinee: Wait, really? I was sure it was prosthetics.
  - WesPalette: I read there was a little on the nose to hide the tape. The rest is pulled skin 😬
  - NightmareNell: That is WORSE. Why is that worse 😭
- MarvelMarc: She looks like a cursed Muppet 💀
  - CapraClara: Do not insult the Muppets like that 😤
  - MarvelMarc: Apologies to the Muppets 🙏😂
- BackRowBella: After the slap she checks if a cheekbone fell off 😂 Best laugh of the film.

## discussion | reaping | spoiler | FinnickLives | Finnick is alive and living with Annie and the baby
I will not be taking questions at this time 🌊
- PageToScreen: I have some bad news about chapter—
  - FinnickLives: LA LA LA CANNOT HEAR YOU 🙉
  - District12Dee: Let them have this 😭
- GerwigGirl: He is teaching the baby to swim right now. I saw it 🥹
  - FinnickLives: A person of culture 🤝
- PopcornPaul: What about the ladder? 👀
  - FinnickLives: What ladder? There are no ladders in District 4 😌
  - LeonRuns98: As a Resident Evil fan, ladders have hurt me too 🪜💔
- Amir24fps: This is not a debate, this is grief 😂
  - FinnickLives: It is a FACT, Amir.

## question | reaping | spoiler | GerwigGirl | Which Panem death still hurts the most?
I read these at school with a box of tissues on my desk 🤧 First I picked Rue. Then I picked Cinna. I should not be allowed to have favourites.
- FinnickLives: Your next favourite was Finnick, wasn't it 😔
  - GerwigGirl: I do not want to talk about it 😭
  - District12Dee: Please stop choosing people. You might be the reaper 💀
- ChapterElla: Rue. Nothing has ever hurt like chapter eighteen 🌼
  - PageToScreen: Prim. The whole story starts because of her and then... no.
  - ChapterElla: Prim is the cruellest. Rue is the saddest. I will defend that 🫡
  - PageToScreen: Accepted, with tears.
- ThirdActTom: Cinna, because nobody even let us say goodbye.

## review | ebenezer | made_cry | NoraMatinee | I did not plan on crying today 😭
I know this story by heart and it still got me. A warm, slightly strange retelling that trusts the old bones of the tale. Take your family and bring tissues.
- CapraClara: I started at the first bell and never stopped 🔔😭
  - NoraMatinee: We were in the same emotional row 🤝
- NightmareNell: Is it scary? I heard Marley is properly scary 👻
  - NoraMatinee: He is! And then it lets you breathe.
  - NightmareNell: I need the breathing part in writing 😂
- ThirdActTom: Lovely, but do we need another Christmas Carol? There are about four hundred.
  - CapraClara: Four hundred and one, and yes 😤
  - Rosebud41: You could say that about Hamlet, Tom.
  - ThirdActTom: And I do! Regularly! 😂
- AudreyAtDawn: Johnny Depp surprised me. He plays the shame, not the jokes 👏

## question | ebenezer | - | Amir24fps | Which Scrooge is YOUR Scrooge? 🎄
Every generation gets a Christmas Carol. Which one do you go back to, and does the new one earn a place next to it?
- CapraClara: The Muppet Christmas Carol. Michael Caine acts as if the Muppets are the Royal Shakespeare Company 😭👏
  - NoraMatinee: He never winks once. That is why it works.
  - Amir24fps: So the best Scrooge film has a frog in it. I accept this 🐸
- Rosebud41: Alastair Sim, 1951. Everything after that is a remake 🎩
  - MissHepburn: Finally, somebody with taste 🥂
  - PopcornPaul: 1951?? Does it have sound? 😅
  - MissHepburn: Paul. Go to your room.
- TildaForever: The new one is the strangest, so it wins for me ✨
  - Rosebud41: Strange is not the same as good.
  - TildaForever: It is at Christmas 😌

## discussion | ebenezer | - | PopcornPaul | Every Marley line made my brain say "you shall not pass"
I tried to be scared of the ghost. I really did 😂 Can you watch Ian McKellen without hearing Gandalf?
- MarvelMarc: He is not a man, he is a mutant 🧲
  - LunaKnight: Moving the chains without touching them. It all fits 😂
- NoraMatinee: I managed it, and it is a wonderful performance if you let it be one 😌
  - PopcornPaul: Do not take me for some conjurer of cheap tricks, Nora 🧙
  - NoraMatinee: I am asking you to leave the cinema 😂
- KubrickStare: A great actor makes you forget. I forgot in about two minutes.
  - PopcornPaul: You also never blink, so I do not trust your data 👁️👁️

## review | minus_zero | masterpiece | JuneKaiju | The most brutal kaiju fight I have seen 🦖🔥
The part I keep thinking about is the control. This Godzilla can turn the beam up or down, so every charge-up is a question instead of a countdown. The sound alone sent shivers down my back.
- TokyoTaro: Watching since the VHS days and I have never heard a cinema go that quiet 🙏
  - JuneKaiju: The silence before the beam! I held my breath 😮‍💨
- BigLizardBen: Manhattan. That is the review. MANHATTAN 🗽💥
  - Theo88: That is not a monster fight, that is a disaster film 😳
  - BigLizardBen: It can be both! That is why it is PEAK 🔥
  - DenisDisciple: Theo is right, though. The horror is at street level.
- Amir24fps: Minus One has the better human story. Zero is louder, not deeper.
  - MothraMia: Louder AND deeper. Watch the faces in the city scenes 😤
  - Amir24fps: I watched the faces. They were running, Mia 😂
  - MothraMia: With DEPTH 🦋

## poll | minus_zero | - | TokyoTaro | -
Two Godzillas enter. Who leaves? 🥶🔥
? Minus One
? Minus Zero
? Both have aura, nobody loses
- BigLizardBen: Zero can turn the beam up. Goodnight 😴💥
  - TokyoTaro: One had a whole country on its knees with the basic settings 😤
  - MothraMia: Where is the Mothra option?? 🦋😡
  - TokyoTaro: Next poll, I promise 😂

## question | minus_zero | - | MothraMia | Should a Godzilla film make you sad?
I came for buildings falling down. I left thinking about the people inside them 😔 Good or bad?
- BigLizardBen: Bad! I want to cheer when he roars 🦖
  - TokyoTaro: The first one, in 1954, is one of the saddest films ever made. Sad is the ORIGINAL.
  - BigLizardBen: And then he did a flying kick in 1973 and it was perfect 🦵
  - TokyoTaro: ...I cannot argue with the flying kick 😂
- JuneKaiju: Good. If nobody matters down there, it is only noise and dust.
  - KeanuBelieves: Sometimes noise and dust is a great Friday 🍿
  - JuneKaiju: Fair. Pacific Rim exists and I love it 🤖
- StarmanSam: The best monsters are weather. You do not cheer for weather ⛈️

## question | clayface | spoiler | GothamGus | How much of this is Matt's own fault?
Some people say he was warned and walked into it. I think everybody around him had already decided to ruin him 💔
- JasonsMask13: He was TOLD to stay away. Rule one of every horror film: listen when they tell you to stay away 🙃
  - GothamGus: His manager, his best friend and the mob set him up! He could have stayed home and still lost 😤
  - JasonsMask13: Home is where I would have been. Safe. With snacks 🍿
  - LunaKnight: "Just stay home" is not a plan when the mob has your address 😂
- ChapterElla: One bad choice at a party is not a crime that deserves THIS 😭
  - ThirdActTom: Agreed, but the film lets him off a little too easily.
  - ChapterElla: Lets him off?! He begs to die, Tom!!
  - ThirdActTom: ...withdrawn 😶
- IrisComics: He made a mistake and they built a trap around it. Both things are true, and that is why it works 🎭
  - GothamGus: This is the correct answer and I am a little annoyed 😂

## discussion | clayface | spoiler | FelixAfterDark | Is he still human by the end?
He does not bleed any more. Each repair takes him further from the face he started with. When does Matt stop being Matt? 🧟
- Ripley79: Biology says no. No blood, no human 👽
  - TildaForever: Then what about the people who bleed and behave like monsters?
  - Ripley79: Terrible humans. Still humans 🤷
  - TildaForever: And he is a kind something-else. I prefer him ✨
- StarmanSam: Ship of Theseus, but the ship is crying 🚢😢
  - PopcornPaul: This comment is better than my degree 😂
- IrisComics: He stops being Matt when nobody remembers Matt. The film remembers him, so he is still in there 💔
  - KubrickStare: Sentimental. He is clay with memories.
  - IrisComics: You are a stare with a keyboard 😂
  - KubrickStare: Respectfully, that is the best thing anybody has called me 👁️

## review | clayface | broke_heart | GothamGus | I came for a monster and got a tragedy 😭
Watching him beg is the hardest scene of the year for me. Tom Rhys Harries keeps Matt visible even when the face is not his any more. And the soundtrack in that scene! I sat through all the credits because I could not get up.
- AudreyAtDawn: I do not even watch comic-book films and I was a wreck 😭
  - GothamGus: Welcome to Gotham. It never gets better 🦇
- PacinoKid: Give this man every role. Bond. Hamlet. The phone book. Hoo-ah!
  - BackRowBella: Bond? No chance, he is too sad for Bond 😂
  - PacinoKid: Bond SHOULD be sad!!
  - DeNiroFan76: He is more of a Q, if you ask me 🤓
  - PacinoKid: Nobody asked you, and I say that with love 😂
- FelixAfterDark: Body horror with a heart. More of this, please 🖤
- ThirdActTom: For once, I have no complaints about the third act. Frame this comment 🖼️

## discussion | clayface | - | PopcornPaul | Clayface will return in Doomsday
And Doomsday will return in Clayface 2 😌
- MarvelMarc: Those are two different studios, Paul 😭
  - PopcornPaul: Clayday will return in Doomface 🫡
  - LunaKnight: Doomface will return in a Clay Fighter remake 💀
  - MarvelMarc: Am I drunk?
  - PopcornPaul: Yes 😂
- GothamGus: Clayface 2 comes out next to Avatar 4, so about 2041 📅
  - Ripley79: I have marked it in my stone tablet 🪨
- ThirdActTom: This thread has a better plot than half the films this year 👏

## question | clayface | - | LunaKnight | Are Clayface's powers a gift or a curse? 🎭
They look awesome. But the more he is hurt, the more they rebuild him into something he did not choose.
- JasonsMask13: Gift. I would be out of every meeting in two seconds 🫠
  - LunaKnight: You would melt in front of your boss and call it a win 😂
- GothamGus: Curse. His feelings change his shape! Imagine that on a bad Monday 😬
  - NightmareNell: I would be a puddle by nine in the morning 😭
  - GothamGus: Same. A stressed puddle.
- IrisComics: A power you cannot control is an illness with good lighting. The film understands that.
  - JasonsMask13: That is very wise and I would still take the powers 😌

## discussion | street_fighter | spoiler | HadoukenHana | Ken as the pure heart is CORRECT 🔥
I have seen the complaints. In the games Ryu is the one who struggles with the Satsui no Hado. Ken only turns when Bison gets into his head.
- DhalsimDev: The purest fighter is RYU. The man owns one bag and a headband 🥋
  - HadoukenHana: Owning nothing is not purity, Dev 😂 He walks around with a murder aura!
  - DhalsimDev: Which he FIGHTS. Every day. That is purity!
  - KaiCombo: Pure does not mean no darkness. It means you keep it on a leash. So... both? 😅
  - HadoukenHana: "Both" is not allowed in a fighting game, Kai 🎮
- BruceLeeroy73: Ken has a family and a home. Ryu has the next fight. Of course Ken is steadier 🏠
  - DhalsimDev: Ryu mastered the power of nothingness. NOTHINGNESS. Explain that 😤
  - BruceLeeroy73: Nothingness is also what is in his fridge 😂
  - DhalsimDev: I am logging off 💀
- SaveRoomSid: I only ever played Blanka and pressed every button. What is a Hado? 🙃
  - HadoukenHana: Sid, please leave the dojo 😂

## question | street_fighter | - | DhalsimDev | Best casting in Street Fighter?
They hired Dhalsim to play Dhalsim 🧘🔥 Vidyut Jammwal walked straight off the select screen. Who else got it right?
- KaiCombo: Vidyut is number one. He moves like that for real 🙌
  - HadoukenHana: He made half the cast look as if they were on a coffee break 😂
  - KaiCombo: Not all of them! Zangief holds his own.
- BackRowBella: Momoa as Blanka. If Aquaman and the Hulk had a baby in a thunderstorm ⚡
  - MarvelMarc: Aquaman, Hulk AND Thor. It is a complicated family 😂
  - DhalsimDev: Blanka is mostly computer work, though.
  - BackRowBella: Really? I thought Jason Momoa could just do that 😳
- ThirdActTom: Three perfect castings and a lot of cosplay. They needed more time with everybody else.
  - HadoukenHana: Cosplay is a compliment in this film, Tom 😤

## review | street_fighter | made_laugh | KeanuBelieves | Dumb, loud and I loved it 🕹️
The fights are clear, the colours are ridiculous and somebody offers toilet paper as prize money 🧻😂 It knows it is a video game. Turn your brain to arcade mode and have a great time.
- PopcornPaul: Three sheets is a very good deal in this economy 🧻
  - KeanuBelieves: Only if you win 😤
  - SaveRoomSid: I bet mine on the wrong fighter 😔
- KubrickStare: It is ninety minutes of shouting.
  - KeanuBelieves: Yes!! Glad you liked it too 😂
  - KubrickStare: That was not...
- BruceLeeroy73: As a kung fu purist, I wanted wider shots. As a child of the arcade, I cheered 🐉
- HadoukenHana: They took the Alpha version of Cammy, brainwashed and weird. Whoever made that decision, I love you 💚

## poll | street_fighter | - | KaiCombo | -
Settle it. Who has the pure heart? ❤️‍🔥
? Ryu
? Ken
? Blanka, he is just a big baby
- DhalsimDev: RYU. I will be here all night 😤
  - HadoukenHana: Then you will be wrong all night 😌

## review | other_mommy | shocked | FelixAfterDark | Coraline, but with more blood and fewer buttons 🧵
Something in the house looks like your mother and the child is the only one who knows. The best scares are the quiet ones, when it is nearly right. It explains less than it should at the end, but I slept with the light on.
- CoralineC: I have been warning everybody about small doors for years 🚪😤
  - FelixAfterDark: Nobody listens to you until there is blood 😂
- NightmareNell: I will not sleep for five years 😱 Why did I go alone?
  - JasonsMask13: Rule two: never go alone 🙃
  - NightmareNell: Where was this advice on Friday, Jason?!
- KingCarrie76: Not scary enough for me. The first half is a masterclass, then it shows too much.
  - FelixAfterDark: I needed ONE clear look at it.
  - KingCarrie76: That one look is where my fear went home 😅
- CapraClara: I called my mother right after. She was confused 🥹😂

## question | other_mommy | spoiler | KingCarrie76 | Why does something that powerful need permission?
It bends reality, but it spends the film talking one little girl into letting it in. Plot hole or the scariest part? 🤔
- ThirdActTom: Plot hole 🕳️ If you can bend reality, bend the door.
  - FelixAfterDark: Force is easy. It wants to be CHOSEN. That is so much creepier 😬
  - ThirdActTom: Then the film should say so. The rules change whenever a scene needs a scare.
  - SalmaReads: The book handles this far better. The asking is the whole idea 📚
- LunaKnight: Vampires need an invitation and nobody complains 🧛
  - ThirdActTom: Vampires cannot fold space, Luna 😂
  - LunaKnight: Vampires have MANNERS.
- ChapterElla: It is lonely. It does not want to win, it wants a place to live. That made me sad 😔
  - KingCarrie76: Feeling sorry for it is how it gets in 👀
  - ChapterElla: Oh no 😨

## discussion | other_mommy | - | JasonsMask13 | She touched it. With her BARE HAND.
Ghost hunters. Professionals. No gloves 🧤😩 Worst decision of the year or the most realistic thing in the film?
- NightmareNell: I screamed "WHY" out loud in the cinema 😭
  - JasonsMask13: And so did everybody else. It brought us together ❤️
- ScorseseSofia: Realistic! They were frauds. She finally met a real one and forgot everything 🤷
  - KingCarrie76: That is lazy writing with a nice excuse.
  - ScorseseSofia: People do silly things when they are amazed. I once touched a hot pan because it was shiny 🍳
  - KingCarrie76: ...I have no answer to that 😂
- Ripley79: Did she learn nothing from Alien? Do not lean over the egg 🥚👽
  - FelixAfterDark: Nobody in a horror film has ever seen a horror film 😔

## poll | other_mommy | - | NightmareNell | -
Who wins in a haunted house? 🏚️😱
? Other Mommy
? Pennywise
? Coraline's Other Mother
? The rent
- KingCarrie76: They have so much in common, they would end up sharing the kid. Awful 🎈
  - PopcornPaul: The rent has never lost a fight 💸
  - NightmareNell: The scariest one on the list 😂

## question | other_mommy | spoiler | PageToScreen | Book ending or film ending? 📖
Without details: the book is bleaker and I think it is far better. Who has done both?
- SalmaReads: Book. I closed it and sat there for ten minutes 😶
  - PageToScreen: The last page! The voice! 😱
  - SalmaReads: DO NOT. People are eating 😂
- FelixAfterDark: Film. I wanted a little air at the end and it gave me some 🌬️
  - KingCarrie76: Horror should not give you air, Felix!
  - FelixAfterDark: Some of us have work in the morning 😂
- CoralineC: Which one has more doors? Asking for safety reasons 🚪👀

## discussion | verity | spoiler | ChapterElla | Lowen is the villain and I will die on this hill 🔪
She moves into another woman's house, career and marriage, and helps decide how that woman should die. And we call her the heroine?
- SalmaReads: Say it LOUDER 👏👏
  - ChapterElla: LOWEN. IS. THE. VILLAIN. 📢
- HitchcockHugo: Verity wrote down how she would kill her own children. Let us not lose the plot 😳
  - ChapterElla: IF the manuscript is true. Big if 👀
  - HitchcockHugo: You are doing exactly what she wants, Ella 😂
  - SalmaReads: Which "she"? That is how good this story is 😭
- PacinoKid: Nobody is talking about JEREMY?? The man is guilty from the first dinner 🍷
  - AudreyAtDawn: He had his reasons 🥺
  - PacinoKid: Audrey, he is handsome, not innocent 😂
  - AudreyAtDawn: I am going to need a minute with that one.
- Amir24fps: They are all terrible. The only victim is the reader 📖💀

## question | verity | spoiler | HitchcockHugo | So... do you believe the manuscript?
Writing exercise or confession? Pick a side and defend it 🕵️
- PageToScreen: Exercise. She writes villains for a living and she was grieving. It is on the page.
  - ThirdActTom: Convenient that the exercise is so detailed 👀
  - PageToScreen: That is called being good at your job, Tom!
  - HitchcockHugo: "My job made me write it" would not hold up in court 😂
- TravisTaxi: Confession. Nobody writes that at two in the morning for fun 🌙
  - ChapterElla: You have clearly never met a writer 😂
- NolanNerd: Both. It starts as an exercise and becomes true while she writes it 🌀
  - TravisTaxi: What does that even mean?
  - NolanNerd: I will need a whiteboard 😌
- MissHepburn: The film never answers and I respect it for that 🎩

## review | verity | made_laugh | BackRowBella | "Sparkling or still?" 💀
I tried to take that scene seriously. My whole row was shaking 😂 It is a trashy, glossy thriller and both leads commit completely. Is it good? I do not know. Did I have fun? Oh yes.
- AudreyAtDawn: The tension in that scene was REAL and you were all laughing?! 😤
  - BackRowBella: The tension was real AND it was funny 😭
  - DeNiroFan76: I would have asked for the bill 🧾
- PopcornPaul: That line sounds like something from an internet forum at three in the morning 💻😂
  - ChapterElla: That is the genre, Paul. Respect the genre 🫡
- KubrickStare: Saying that with a straight face is a real acting achievement. I am serious.
- ScorseseSofia: Not everything has to be cinema. But this was, a little bit, cinema 🙌

## discussion | verity | - | PopcornPaul | I have now seen all of Verity in short clips 📱
One scene at a time, out of order, with somebody else's music on top 😂 Does it count?
- KubrickStare: No.
  - PopcornPaul: But I know the whole plot!
  - KubrickStare: No.
- ScorseseSofia: Paul, a film is not a list of things that happen 😭
  - PopcornPaul: It was forty clips. That is longer than some films 😤
  - ScorseseSofia: I am going to buy you a ticket 🎟️
  - PopcornPaul: Large popcorn too? 🍿
  - ScorseseSofia: ...yes 😂
- HitchcockHugo: You saw the ending before the beginning. For a mystery. A MYSTERY 🕵️💔

## review | resident_evil | loved | SaveRoomSid | Finally, somebody plays it like a first-timer 🧟
Bryan is all of us on a first run: scared, improvising and leaving the useful item behind 😂 Funny and frightening in equal parts, and the first-person shots are a treat instead of a gimmick.
- LeonRuns98: The first-person shot looked CRAZY 🔥 I leaned left in my seat.
  - SaveRoomSid: I was looking for the map button 😂
- KingCarrie76: Too funny for me. I want fear, not jokes 😐
  - FelixAfterDark: Have you played them? They have always been silly! There is a boulder!
  - KingCarrie76: The boulder is not in the scary ones 😤
  - LeonRuns98: "Why so mean, man?" while running for your life IS Resident Evil 😂
- NightmareNell: Literally me with a controller. Terrified and turning in circles 😱🎮
- Ripley79: Good monster, good corridors, one idiot with a heart. I am in 👽

## discussion | resident_evil | spoiler | LeonRuns98 | "THE LADDER!" 🪜😭
Every player who ever left an item behind and had to go all the way back felt that scene in their bones.
- SaveRoomSid: The valve handle. In the item box. On the other side of the map 💀
  - LeonRuns98: The pain is universal 🤝
  - HadoukenHana: "Oh nice, ammo!" ...for a gun you walked past an hour ago 😂
- JasonsMask13: Me: smart, he will climb down. Me: oh, he is trapping the dog, clever! Me: Bryan, no 😔
  - NightmareNell: "Bryan no" should be the title 😭
  - SaveRoomSid: In his defence, I also thought the hook would hold.
  - JasonsMask13: That is why neither of you would survive 😂
- FinnickLives: Can films please leave ladders alone 🥺
  - LeonRuns98: Oh no. Come here 🫂

## question | resident_evil | spoiler | Amir24fps | Did the climax work for you?
I loved the first hour, then the ending lost me. My friends had the opposite reaction 🤷
- SaveRoomSid: It worked! Bryan did great for a complete beginner. I blame those scientists 😤
  - Amir24fps: Blaming the side characters is the most Resident Evil defence there is 😂
  - SaveRoomSid: They had ONE job! They always have one job!
- ThirdActTom: FINALLY somebody else. The tension was small rooms and few bullets. The ending gives up both.
  - LeonRuns98: The games end with a rocket launcher, Tom. Every time 🚀
  - ThirdActTom: Then the games also lose me in the third act 😌
  - LeonRuns98: You have made an entire personality out of this 😂
  - ThirdActTom: Look at my username, Leon.
- PopcornPaul: Big monster, loud noise, I was happy 🍿
- KeanuBelieves: Hot take: the ending is the best part. Whoa.

## question | resident_evil | - | HadoukenHana | Best video game film ever? 🎮🏆
Resident Evil and Street Fighter in the same autumn. We are eating well. What is number one now?
- LeonRuns98: This Resident Evil and it is not close 🧟
  - KaiCombo: Street Fighter had better fights!
  - LeonRuns98: Resident Evil had a FILM around the fights 😂
  - HadoukenHana: Violence in my own comments 😭
- BruceLeeroy73: Mortal Kombat, 1995. The music alone 🎶🐉
  - KeanuBelieves: The techno theme is stuck in my head again. Thank you and how dare you 😂
- ThirdActTom: None of them. I said what I said 😌
  - SaveRoomSid: Tom, do you like ANYTHING? 😭
  - ThirdActTom: Clayface! I put it in writing!

## poll | resident_evil | - | LeonRuns98 | -
You are in that house. What do you do? 🏚️🧟
? Hoard ammo and never use it
? Run in circles
? Forget the ladder
? Go home, I am not paid enough
- SaveRoomSid: I feel personally attacked by the first option 😂
  - LeonRuns98: It was written about you 🫵
'''

# name | owner | films (keys of the script's FILMS)
COLLECTIONS = '''
Comic-book films with something to say | IrisComics | logan spider_verse black_panther unbreakable clayface
Villains who steal the film 😈 | LunaKnight | dark_knight doomsday black_panther the_batman
Gotham after dark | GothamGus | the_batman dark_knight clayface
Swing by any time 🕸️ | PeterP2099 | spider_verse black_panther logan
See it on the biggest screen | Theo88 | dune1 dune2 dune3 interstellar space_odyssey
The road to Arrakis 🏜️ | ArrakisAna | dune1 dune2 dune3
Quiet sci-fi, big questions | StarmanSam | arrival blade_runner space_odyssey interstellar
Denis, in order of loudness | DenisDisciple | arrival blade_runner dune1 dune2 dune3
Explain it to me again 🌀 | NolanNerd | memento interstellar arrival matrix
In space, somebody is screaming 👽 | Ripley79 | alien the_thing space_odyssey
Read the book first 📚 | SalmaReads | gone_girl verity other_mommy reaping no_country
Adaptations that got it right | PageToScreen | pride little_women lambs arrival
One-sitting thrillers | ChapterElla | verity gone_girl lambs seven
Lights off, phone away | FelixAfterDark | the_thing alien hereditary babadook quiet_place
Do not open the small door 🚪 | CoralineC | coraline other_mommy babadook hereditary
I watched these through my fingers 😱 | NightmareNell | hereditary quiet_place other_mommy resident_evil
Big monsters, bigger feelings 🦖 | JuneKaiju | minus_one minus_zero king_kong pacific_rim jurassic_park
Large lizards only | BigLizardBen | minus_one minus_zero jurassic_park
Fight scenes you can follow 🥋 | KaiCombo | ip_man enter_dragon john_wick matrix fury_road
Whoa. | KeanuBelieves | matrix john_wick
From the console to the cinema 🎮 | HadoukenHana | street_fighter resident_evil
December matinees 🎄 | NoraMatinee | muppet_carol wonderful_life ebenezer klaus holdovers
I cried, so what 😭 | CapraClara | wonderful_life klaus little_women muppet_carol
Endings worth arguing about | Amir24fps | whiplash no_country parasite memento verity
Never trust the narrator | HitchcockHugo | usual_suspects gone_girl memento verity
Good all the way to the end | ThirdActTom | whiplash parasite clayface seven
Women who write their own story | GerwigGirl | little_women pride reaping arrival
Absolutely cinema 🙌 | ScorseseSofia | parasite no_country whiplash space_odyssey
Fifty films to see before you argue with me | ScorseseSofia | godfather godfather2 goodfellas taxi_driver casablanca kane psycho vertigo rear_window angry_men singin samurai space_odyssey clockwork shining jaws alien the_thing blade_runner empire et bttf die_hard schindler pulp_fiction shawshank heat seven fight_club matrix spirited_away mood_love amelie city_god oldboy pan no_country blood dark_knight social_network inception whiplash fury_road moonlight get_out parasite portrait past_lives oppenheimer sinners
A year of film nights 🍿 | PopcornPaul | bttf jurassic_park die_hard jaws matrix toy_story up ratatouille coco lion_king wall_e inside_out spirited_away totoro klaus muppet_carol holdovers wonderful_life groundhog truman gump shawshank gladiator fellowship return_king star_wars empire t2 terminator aliens maverick knives_out budapest barbie everything spiderman2 spider_verse endgame infinity_war black_panther john_wick fury_road pacific_rim minus_one inception interstellar prestige titanic
Animation is cinema 🎨 | PeterP2099 | spider_verse spirited_away totoro mononoke your_name akira toy_story up wall_e inside_out coco ratatouille lion_king klaus coraline
Horror, from "fine" to "never again" 😱 | NightmareNell | jaws quiet_place coraline get_out sinners weapons other_mommy resident_evil alien psycho babadook lambs the_thing seven shining witch midsommar hereditary
Films that broke my heart 💔 | CapraClara | up coco et titanic gump schindler shawshank your_name past_lives moonlight la_la_land eternal_sunshine logan arrival interstellar portrait mood_love inside_out lion_king wonderful_life endgame reaping clayface everything
Somebody here is lying 🕵️ | HitchcockHugo | usual_suspects prestige gone_girl verity shutter memento oldboy parasite knives_out anatomy departed vertigo psycho rear_window prisoners zodiac inception fight_club joker seven
Crime does not pay, but it looks fantastic | PacinoKid | godfather godfather2 goodfellas heat pulp_fiction departed taxi_driver joker no_country drive nightcrawler sicario city_god usual_suspects seven zodiac wolf the_batman dark_knight blood django prisoners
Space, robots and the end of the world 🚀 | Ripley79 | alien aliens space_odyssey star_wars empire interstellar arrival blade_runner dune1 dune2 dune3 terminator t2 matrix wall_e akira et her tenet pacific_rim minus_one minus_zero fury_road the_thing quiet_place everything
All of Nolan's homework, marked | NolanNerd | memento prestige dark_knight inception interstellar tenet oppenheimer
Black and white and better than yours 🎩 | MissHepburn | kane casablanca psycho angry_men wonderful_life samurai king_kong schindler
Loud films for quiet people 💥 | KeanuBelieves | matrix john_wick fury_road die_hard terminator t2 aliens heat gladiator maverick pacific_rim jurassic_park dark_knight inception street_fighter ip_man enter_dragon django basterds endgame infinity_war spiderman2 black_panther minus_zero
One great director each 🎬 | KubrickStare | shining clockwork space_odyssey psycho vertigo rear_window kane taxi_driver goodfellas schindler jaws pulp_fiction seven zodiac social_network blood no_country samurai mood_love parasite oldboy dune2 oppenheimer spirited_away budapest
The nineties were ridiculous | BackRowBella | goodfellas lambs t2 jurassic_park schindler muppet_carol groundhog lion_king pulp_fiction shawshank gump seven heat usual_suspects toy_story mononoke titanic truman ryan matrix fight_club
Autumn 2026, the complete set 🍂 | MarvelMarc | resident_evil verity other_mommy street_fighter clayface minus_zero ebenezer reaping dune3 doomsday
Love stories, happy or not 🌹 | AudreyAtDawn | casablanca pride la_la_land titanic mood_love portrait past_lives her eternal_sunshine lost_translation amelie your_name little_women moonlight singin up wall_e vertigo everything
Subtitles are not homework 🌍 | TildaForever | parasite oldboy samurai mood_love amelie pan city_god portrait anatomy minus_one minus_zero spirited_away totoro mononoke your_name akira ip_man past_lives
The Top 250 made me argue 🏆 | Amir24fps | godfather godfather2 dark_knight angry_men schindler return_king fellowship pulp_fiction gump inception fight_club empire matrix interstellar goodfellas cuckoo seven wonderful_life lambs ryan samurai green_mile city_god t2 bttf gladiator spirited_away parasite psycho departed whiplash prestige american_history_x casablanca good_will amadeus dark_knight_rises requiem v_vendetta the_father across_spiderverse oldboy eternal_sunshine shutter truman
War, without the glory 🕊️ | TravisTaxi | apocalypse_now full_metal_jacket strangelove grave_fireflies the_pianist life_beautiful schindler ryan minus_one casablanca pan basterds oppenheimer
The other half of the Top 250 | HitchcockHugo | good_bad_ugly apocalypse_now strangelove full_metal_jacket scarface life_beautiful grave_fireflies reservoir_dogs the_pianist kill_bill beautiful_mind rear_window kane singin mononoke your_name coco toy_story up wall_e jaws alien aliens the_thing shining vertigo amelie pan heat taxi_driver
Courtrooms, and who is really on trial ⚖️ | SalmaReads | nuremberg witness mockingbird m_1931 a_separation capernaum angry_men the_hunt
Silent, and still the loudest 🎩 | HitchcockHugo | modern_times city_lights the_kid great_dictator metropolis
Fathers who have a lot to answer for 👞 | TildaForever | ran incendies dangal nemo like_stars catch_me last_crusade jedi
Films that need a long talk afterwards | SalmaReads | the_father requiem american_history_x cuckoo green_mile good_will amadeus odyssey hail_mary arrival past_lives anatomy moonlight v_vendetta
The best of this century so far | WesPalette | spirited_away mood_love fellowship return_king city_god oldboy eternal_sunshine pan no_country blood zodiac prestige dark_knight wall_e up social_network inception drive her budapest whiplash fury_road inside_out arrival moonlight la_la_land get_out lady_bird spider_verse parasite portrait everything past_lives anatomy oppenheimer barbie sinners weapons one_battle
'''
