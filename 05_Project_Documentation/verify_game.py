"""Deterministic rules checks for the paper prototype. Run with Python 3.10+."""

from collections import Counter
from dataclasses import dataclass
from random import Random
from statistics import mean

EVENTS = {1: ('PLAY', -1), 2: ('PLAY', -1), 3: ('LIFE', 1),
          4: ('LIFE', 1), 6: ('PLAY', -1)}
BONUS = {8: 6, 7: 4, 6: 3, 5: 1, 4: 0, 3: -2, 2: -4, 1: -6}
DECK = (2, 2, 2, 2, 3, 3, 3, 3, 'J', 'Q', 'K', 'A')


@dataclass
class Player:
    energy: int = 8
    xp: int = 0
    streak: int = 0


class Game:
    def __init__(self, size, seed=0):
        self.players = [Player() for _ in range(size)]
        self.random = Random(seed)
        self.lead = 0
        self.force = False
        self.round = 0
        self.choices = {}
        self.pending_rolls = set()
        self.moves = Counter()
        self.log = []

    @property
    def active(self):
        return [i for i,p in enumerate(self.players) if p.energy > 0]

    @property
    def early_end(self):
        return len(self.active) < 2

    def energy(self, group, change):
        group = set(group) & set(self.active)
        for i in group:
            self.players[i].energy = min(8,max(0,self.players[i].energy+change))
        self.pending_rolls.intersection_update(self.active)

    def neighbors(self, i, direction):
        n=len(self.players)
        return next(((i+k*direction)%n for k in range(1,n)
                     if self.players[(i+k*direction)%n].energy),None)

    def apply_card(self, i, card):
        self.moves[f'card {card}']+=1
        if isinstance(card,int):
            self.players[i].xp+=card
            self.pending_rolls.add(i)
        elif card=='J' and all(choice=='PLAY' for choice in self.choices.values()):
            self.players[i].xp+=1
        elif card=='Q' and self.players[i].streak>=2:
            self.players[i].xp+=3
        elif card=='K':
            self.energy(self.active,-1)
        elif card=='A' and self.round<7:
            self.force=True

    def apply_die(self, i, face, target=None, votes=None):
        self.moves[f'die {face}']+=1
        player=self.players[i]
        peers=[j for j in self.active if j!=i]
        if face==1:
            self.energy({self.neighbors(i,-1),self.neighbors(i,1)}-{None},1)
        elif face==2 and player.energy>=2:
            eligible=[j for j in peers if self.players[j].energy<8]
            if target in eligible:
                self.energy([i],-1)
                self.energy([target],1)
        elif face==3 and target in peers:
            self.energy([i,target],-1)
        elif face==4:
            right=self.neighbors(i,-1)
            if right is not None:
                rival=self.players[right]
                hit=[j for j in (i,right) if self.players[j].xp==max(player.xp,rival.xp)]
                self.energy(hit,-1)
        elif face==5:
            hit=[j for j in self.active if self.choices.get(j)=='PLAY']
            if len(hit)>=2:
                self.energy(hit,-1)
        elif face==6 and all(votes.get(j,False) for j in self.active):
            self.energy(self.active,1)

    def event(self):
        if self.round in EVENTS:
            choice, change=EVENTS[self.round]
            self.energy([j for j in self.active if self.choices[j]==choice],change)

    def score(self):
        scores={i:self.players[i].xp+BONUS[self.players[i].energy] for i in self.active}
        winning=[i for i,score in scores.items() if score==max(scores.values())]
        return scores,winning

    def play_round(self, choices, cards=None, faces=None):
        assert self.round<7 and not self.early_end
        self.round+=1
        self.choices={i: 'PLAY' if self.force else choices[i] for i in self.active}
        self.force=False
        n=len(self.players)
        order=[(self.lead+k)%n for k in range(n)]
        start_draws=sum(n for k,n in self.moves.items() if k.startswith('card '))
        start_rolls=sum(n for k,n in self.moves.items() if k.startswith('die '))
        for i in order:
            if self.early_end:
                break
            if i not in self.active:
                continue
            p=self.players[i]
            choice=self.choices[i]
            self.moves[choice]+=1
            if choice=='LIFE':
                self.energy([i],1)
                p.streak=0
            else:
                self.energy([i],-1)
                if not p.energy or self.early_end:
                    continue
                p.streak+=1
                if p.streak>=2:
                    p.xp+=1
                self.apply_card(i,next(cards) if cards is not None else self.random.choice(DECK))
        for i in order:
            if self.early_end:
                break
            if i not in self.pending_rolls:
                continue
            peers=[j for j in self.active if j!=i]
            face=next(faces) if faces is not None else self.random.randint(1,6)
            if face==2:
                eligible=[j for j in peers if self.players[j].energy<8]
                target=self.random.choice(eligible) if eligible and self.random.random()<.50 else None
            else:
                target=self.random.choice(peers)
            votes={j:self.random.random()<.85 for j in self.active}
            self.apply_die(i,face,target,votes)
            self.pending_rolls.discard(i)
        if not self.early_end:
            self.event()
        self.pending_rolls.clear()
        self.log.append((''.join(self.choices.get(i,'—')[0] for i in range(n)),
                         sum(n for k,n in self.moves.items() if k.startswith('card '))-start_draws,
                         sum(n for k,n in self.moves.items() if k.startswith('die '))-start_rolls,
                         [p.energy for p in self.players]))
        if not self.early_end:
            self.lead=self.neighbors(self.lead,1)

    def run(self):
        thresholds=[self.random.choice([2,4,5]) for _ in self.players]
        while self.round<7 and not self.early_end:
            choices={}
            for i in self.active:
                p=self.players[i]
                cost=EVENTS.get(self.round+1,('',0))
                preference=p.energy-thresholds[i]+(p.streak>0)-int(cost==('PLAY',-1))
                choices[i]='PLAY' if preference+self.random.uniform(-2.0,1.5)>=0 else 'LIFE'
            self.play_round(choices)
            assert all(0<=p.energy<=8 and p.xp>=0 and p.streak<=self.round for p in self.players)
        scores,winners=self.score()
        assert (self.round==7 or self.early_end) and (bool(winners)==bool(self.active))
        assert set(scores)==set(self.active)
        return self


def edge_checks():
    g=Game(3)
    g.play_round({0:'PLAY',1:'LIFE',2:'LIFE'},iter(['Q']))
    assert g.players[0].xp==0 and g.players[0].streak==1
    g.play_round({0:'PLAY',1:'LIFE',2:'LIFE'},iter(['Q']))
    assert g.players[0].xp==4 and g.players[0].streak==2
    g.play_round({0:'LIFE',1:'LIFE',2:'LIFE'})
    assert g.players[0].streak==0 and g.players[1].energy==8
    print('PASS  Q at Streak 1/2, normal +1 bonus, LIFE reset, Energy cap')

    g=Game(3)
    g.round=6
    g.apply_card(0,'A')
    g.apply_card(0,'A')
    assert g.force
    g.players[0]=Player(1,5,2)
    g.play_round({i:'LIFE' for i in range(3)},iter(['A',2]),iter([1]))
    assert not g.force and list(g.choices.values())==['PLAY']*3
    assert (g.players[0].energy,g.players[0].streak,g.players[0].xp)==(0,2,5)
    assert g.moves['card A']==3
    print('PASS  repeated A, forced choice over LIFE, 1-Energy cost, A in final round')

    g=Game(4)
    g.players[0].energy=2
    g.players[1].energy=1
    g.players[2].energy=6
    g.players[3].energy=4
    g.play_round({0:'PLAY',1:'PLAY',2:'PLAY',3:'LIFE'},iter(['K',2]),iter([1]))
    assert [p.energy for p in g.players]==[0,0,3,5]
    assert g.moves['card 2']==1 and g.moves['die 1']==1
    print('PASS  K eliminates drawer and later actor; dice precede a separate fixed penalty')

    g=Game(4)
    g.play_round(dict.fromkeys(range(4),'PLAY'),iter([3,3,2,'K']),iter([6,6,6]))
    assert g.moves['die 6']==3
    g.players[1].energy=0
    g.players[2].energy=0
    assert g.neighbors(0,-1)==3 and g.neighbors(0,1)==3
    g.players[3].energy=4
    g.apply_die(0,1)
    assert g.players[3].energy==5
    g.players[0].energy=2
    g.apply_die(0,2,0)
    assert g.players[0].energy==2
    g.players[3].energy=8
    g.apply_die(0,2,3)
    assert g.players[0].energy==2
    g.players[3].energy=4
    g.apply_die(0,2,3)
    assert (g.players[0].energy,g.players[3].energy)==(1,5)
    g.apply_die(0,2,3)
    assert (g.players[0].energy,g.players[3].energy)==(1,5)
    g.players[0].xp=g.players[3].xp=9
    g.apply_die(0,4)
    assert (g.players[0].energy,g.players[3].energy)==(0,4)
    g.apply_die(3,4)
    assert g.players[3].energy==4
    assert g.score()==({3:9},[3])
    print('PASS  skip dead neighbors, one recipient from two directions, legal transfers, rivalry tie and no opponent')

    g=Game(4)
    g.choices={0:'PLAY',1:'PLAY',2:'LIFE',3:'PLAY'}
    g.players[2].energy=0
    g.players[1].energy=0
    g.players[0].energy=g.players[3].energy=4
    g.apply_card(0,'J')
    assert g.players[0].xp==0
    g.choices[2]='PLAY'
    g.apply_card(0,'J')
    assert g.players[0].xp==1
    g.apply_die(0,5)
    assert (g.players[0].energy,g.players[3].energy)==(3,3)
    g.choices[3]='LIFE'
    g.apply_die(0,5)
    assert (g.players[0].energy,g.players[3].energy)==(3,3)
    g.apply_die(0,6,votes={0:True,1:False,2:False,3:False})
    assert g.players[0].energy==3
    g.apply_die(0,6,votes={0:True,1:False,2:False,3:True})
    assert (g.players[0].energy,g.players[3].energy)==(4,4)
    print('PASS  J reveal snapshot, Group Queue live count, active-only unanimous vote')

    g=Game(3)
    g.players[0].energy=2
    g.players[1].energy=2
    g.players[2].energy=1
    g.play_round(dict.fromkeys(range(3),'PLAY'),iter([2,'K']))
    assert g.early_end and g.score()==({},[]) and not any(k.startswith('die ') for k in g.moves)
    g=Game(3)
    g.players[0].energy=g.players[1].energy=1
    g.play_round({0:'PLAY',1:'PLAY',2:'PLAY'},iter([]))
    assert g.active==[2] and g.moves['PLAY']==2 and g.players[2].energy==8
    g=Game(3)
    g.players[0].energy=g.players[1].energy=2
    g.play_round({0:'PLAY',1:'PLAY',2:'LIFE'},iter([2,2]),iter([2,2]))
    assert g.active==[2] and g.players[2].energy==8
    g=Game(3)
    g.players[0].energy=2
    g.players[1].energy=1
    g.play_round({0:'PLAY',1:'LIFE',2:'LIFE'},iter([2]),iter([3]))
    assert g.players[0].energy==0
    print('PASS  simultaneous all-out, one survivor before actions, event elimination, Co-op elimination')

    g=Game(3)
    for _ in range(7):
        g.play_round(dict.fromkeys(range(3),'LIFE'))
    assert g.score()==({0:6,1:6,2:6},[0,1,2])
    assert sum(g.moves[f'card {c}'] for c in set(DECK))==0
    assert g.lead==1
    print('PASS  all LIFE, no draws, rotation, full-length shared win')


def summarize(size):
    games=[Game(size,seed).run() for seed in range(1000,1500)]
    full=[g for g in games if g.round==7]
    samples=[g for g in full if len(g.active)>=2]
    sample=samples[0]
    print(f'\n{size} seats | {len(full)}/500 reach R7, '
          f'{sum(not g.active for g in games)} all out, '
          f'{sum(len(g.active)==1 for g in games)} sole-survivor ends')
    print(f'Full-length averages: {mean(sum(a+b for key,a,b,e in g.log) for g in full):.1f} draw/roll operations, '
          f'{mean(sum(a for key,a,b,e in g.log) for g in full):.1f} draws, '
          f'{mean(sum(b for key,a,b,e in g.log) for g in full):.1f} rolls')
    print('Sample seed',1000+games.index(sample),'(zero-based seats in the scoring output)')
    for i,(choices,draws,rolls,energy) in enumerate(sample.log,1):
        print(f'R{i} {choices} | {draws} draw(s) / {rolls} roll(s) | Energy {energy}')
    print('Scores and winner seats',sample.score())


if __name__=='__main__':
    edge_checks()
    summarize(3)
    summarize(8)
