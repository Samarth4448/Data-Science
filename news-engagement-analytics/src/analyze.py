"""Chronological offline evaluation of news-share prioritization on public UCI data."""
from __future__ import annotations
import argparse, hashlib, json, math, sqlite3, urllib.request, zipfile
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, average_precision_score, balanced_accuracy_score, precision_score, recall_score, confusion_matrix
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data' / 'online_news_popularity.zip'
OUT = ROOT / 'outputs'
URL = 'https://archive.ics.uci.edu/static/public/332/online+news+popularity.zip'
SEED = 42
CAPACITY = 0.20
SHARE_QUANTILE = 0.75
COUNT = ['n_tokens_title','n_tokens_content','num_hrefs','num_self_hrefs','num_imgs','num_videos','average_token_length','num_keywords']
RATE = ['n_unique_tokens','n_non_stop_words','n_non_stop_unique_tokens','global_subjectivity','global_rate_positive_words','global_rate_negative_words','rate_positive_words','rate_negative_words','title_subjectivity','abs_title_subjectivity']
SIGNED = ['global_sentiment_polarity','avg_positive_polarity','min_positive_polarity','max_positive_polarity','avg_negative_polarity','min_negative_polarity','max_negative_polarity','title_sentiment_polarity','abs_title_sentiment_polarity']
CHANNELS = ['data_channel_is_lifestyle','data_channel_is_entertainment','data_channel_is_bus','data_channel_is_socmed','data_channel_is_tech','data_channel_is_world']
WEEKDAYS = ['weekday_is_monday','weekday_is_tuesday','weekday_is_wednesday','weekday_is_thursday','weekday_is_friday','weekday_is_saturday','weekday_is_sunday']
FEATURES = COUNT + RATE + SIGNED + CHANNELS + WEEKDAYS

def load(path):
    if not path.exists():
        path.parent.mkdir(parents=True,exist_ok=True)
        urllib.request.urlretrieve(URL, path)
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    with zipfile.ZipFile(path) as z:
        name = next(n for n in z.namelist() if n.endswith('OnlineNewsPopularity.csv'))
        df = pd.read_csv(z.open(name))
    df.columns = df.columns.str.strip()
    return df,sha

def channel(df):
    mapping = dict(zip(CHANNELS,['Lifestyle','Entertainment','Business','Social media','Technology','World']))
    active = df[CHANNELS].eq(1)
    out = active.idxmax(axis=1).map(mapping).where(active.sum(axis=1).eq(1),'Other / mixed')
    return out

def clean(raw):
    df=raw.copy(); initial=len(df)
    duplicate=int(df.duplicated('url').sum()); df=df.drop_duplicates('url',keep='first').copy()
    invalid_target=int((df['shares'].isna() | df['shares'].lt(0)).sum())
    df=df[df['shares'].notna() & df['shares'].ge(0) & df['timedelta'].notna()].copy()
    df['publication_day']=pd.Timestamp('2015-01-08')-pd.to_timedelta(df['timedelta'].round().astype(int), unit='d')
    df['channel']=channel(df)
    invalid_rates={}
    for c in RATE:
        invalid=~df[c].between(0,1) & df[c].notna(); invalid_rates[c]=int(invalid.sum()); df.loc[invalid,c]=np.nan
    for c in SIGNED:
        invalid=~df[c].between(-1,1)&df[c].notna(); invalid_rates[c]=int(invalid.sum()); df.loc[invalid,c]=np.nan
    for c in COUNT:
        df.loc[df[c]<0,c]=np.nan
        df[c]=np.log1p(df[c])
    df=df.sort_values(['publication_day','url']).reset_index(drop=True)
    qa={'raw_rows':initial,'unique_eligible_rows':len(df),'duplicate_urls_removed':duplicate,'invalid_target_rows_removed':invalid_target,'invalid_rates_replaced_with_missing':sum(invalid_rates.values()),'feature_count':len(FEATURES),'invalid_by_feature':invalid_rates}
    return df,qa

def top_k(y,score,k):
    order=np.argsort(-np.asarray(score),kind='stable')[:k]
    mask=np.zeros(len(y),dtype=bool);mask[order]=True
    return mask,float(np.asarray(y)[mask].mean()),int(np.asarray(y)[mask].sum())

def metrics(y,score):
    pred=(np.asarray(score)>=.5).astype(int)
    return {'roc_auc':float(roc_auc_score(y,score)),'average_precision':float(average_precision_score(y,score)),'balanced_accuracy_at_0_5':float(balanced_accuracy_score(y,pred)),'precision_at_0_5':float(precision_score(y,pred,zero_division=0)),'recall_at_0_5':float(recall_score(y,pred,zero_division=0))}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--data',type=Path,default=DATA);args=parser.parse_args();OUT.mkdir(exist_ok=True)
    raw,sha=load(args.data); df,qa=clean(raw)
    days=np.sort(df.publication_day.unique()); split1=days[math.floor(.70*len(days))];split2=days[math.floor(.85*len(days))]
    train=df[df.publication_day<split1].copy();valid=df[(df.publication_day>=split1)&(df.publication_day<split2)].copy();test=df[df.publication_day>=split2].copy()
    # All splits are publication days, not individual random rows. Threshold learned on training only.
    threshold=float(train.shares.quantile(SHARE_QUANTILE));
    for frame in (train,valid,test):frame['high_share']=(frame.shares>=threshold).astype(int)
    assert train.publication_day.max()<valid.publication_day.min() and valid.publication_day.max()<test.publication_day.min()
    assert not set(train.url)&set(test.url)
    assert all(c in df for c in FEATURES) and not any(c=='shares' or c=='timedelta' or 'shares' in c or c.startswith('kw_') or c.startswith('LDA_') for c in FEATURES)
    num=COUNT+RATE+SIGNED; cats=CHANNELS+WEEKDAYS
    prep=ColumnTransformer([('num',Pipeline([('impute',SimpleImputer(strategy='median')),('scale',StandardScaler())]),num),('category',SimpleImputer(strategy='most_frequent'),cats)])
    model=Pipeline([('prep',prep),('classifier',LogisticRegression(class_weight='balanced',max_iter=1200,random_state=SEED))])
    model.fit(train[FEATURES],train.high_share)
    rate=float(train.high_share.mean()); channel_rate=train.groupby('channel').high_share.mean().to_dict()
    records=[]; selections={}; ytest=None
    for label,frame in [('validation',valid),('test',test)]:
        y=frame.high_share.to_numpy(); model_score=model.predict_proba(frame[FEATURES])[:,1]; category_score=frame.channel.map(channel_rate).fillna(rate).to_numpy()
        # A change of editorial ranking, not an estimate of causal engagement lift.
        k=math.ceil(len(frame)*CAPACITY); base=float(y.mean()); mask,precision,hits=top_k(y,model_score,k); cmask,catprecision,chits=top_k(y,category_score,k)
        for method,pre,hit,score in [('Expected random selection',base,k*base,np.full(len(y),rate)),('Training channel-rate baseline',catprecision,chits,category_score),('Logistic regression',precision,hits,model_score)]:
            row={'split':label,'method':method,'articles':len(frame),'selected_at_20_pct':k,'high_share_articles_in_selection':hit,'precision_at_20_pct':pre,'relative_lift_vs_random':pre/base-1}
            row.update(metrics(y,score));records.append(row)
        selections[label]=(mask,cmask,precision,catprecision,base,k,model_score,category_score)
    m=pd.DataFrame(records); m.to_csv(OUT/'model_metrics.csv',index=False,float_format='%.8f')
    mask,cmask,precision,catprecision,base,k,model_score,category_score=selections['test']
    test=test.assign(score=model_score,model_selected=mask.astype(int),category_selected=cmask.astype(int))
    test['month']=test.publication_day.dt.to_period('M').astype(str)
    # SQL aggregates used for dashboard, with direct reconciliation against pandas.
    con=sqlite3.connect(':memory:');test[['month','channel','shares','high_share','score','model_selected','category_selected']].to_sql('holdout',con,index=False)
    queries=(ROOT/'src'/'summary.sql').read_text().split('-- QUERY: ')
    outputs={}
    for block in queries[1:]:
        name,q=block.split('\n',1); outputs[name.strip()]=pd.read_sql_query(q,con);outputs[name.strip()].to_csv(OUT/(name.strip()+'.csv'),index=False,float_format='%.6f')
    con.close(); assert int(outputs['channel_summary'].articles.sum())==len(test);assert int(outputs['channel_summary'].high_share_articles.sum())==int(test.high_share.sum())
    assert int(outputs['ranking_summary'].selected_articles.iloc[0])==k; assert int(outputs['ranking_summary'].selected_high_share.iloc[0])==int(test.loc[test.model_selected.eq(1),'high_share'].sum())
    names=model.named_steps['prep'].get_feature_names_out(FEATURES);coeff=pd.DataFrame({'feature':names,'coefficient':model.named_steps['classifier'].coef_[0]}).sort_values('coefficient',ascending=False);coeff.to_csv(OUT/'model_coefficients.csv',index=False,float_format='%.6f')
    split=pd.DataFrame([{'split':n,'articles':len(d),'first_publication_date':d.publication_day.min().strftime('%Y-%m-%d'),'last_publication_date':d.publication_day.max().strftime('%Y-%m-%d'),'high_share_rate':d.high_share.mean()} for n,d in [('train',train),('validation',valid),('test',test)]]);split.to_csv(OUT/'split_summary.csv',index=False,float_format='%.6f')
    summary={'dataset_sha256':sha,'source_doi':'10.24432/C5NS3V','high_share_threshold':threshold,'selection_capacity':CAPACITY,'qa':qa,'split':split.to_dict('records'),'test_random_expected_precision':base,'test_channel_baseline_precision':catprecision,'test_model_precision':precision,'test_model_lift_vs_random':precision/base-1,'test_model_lift_vs_channel':precision/catprecision-1,'test_model_roc_auc':float(roc_auc_score(test.high_share,model_score)),'test_model_average_precision':float(average_precision_score(test.high_share,model_score)),'test_model_selected_articles':k,'test_model_selected_high_share':int(test.loc[test.model_selected.eq(1),'high_share'].sum())}
    (OUT/'evaluation_summary.json').write_text(json.dumps(summary,indent=2))
    # Reproducible visual: precisely labeled offline holdout results.
    plt.style.use('seaborn-v0_8-whitegrid');fig,ax=plt.subplots(1,2,figsize=(11.5,5.8),gridspec_kw={'width_ratios':[1,1.15]})
    fig.patch.set_facecolor('#F8FAFC'); colors=['#8799a8','#5296a1','#087d83']; vals=[base,catprecision,precision]
    bars=ax[0].bar(['Expected\nrandom','Channel\nrate','Logistic\nregression'],np.array(vals)*100,color=colors,width=.64);ax[0].set_title('A. High-share precision at fixed 20% capacity',loc='left',fontsize=11,fontweight='bold');ax[0].set_ylabel('High-share articles in selection (%)'); ax[0].set_ylim(0,max(vals)*122)
    for bar,val in zip(bars,vals):ax[0].text(bar.get_x()+bar.get_width()/2,bar.get_height()+.8,f'{val*100:.1f}%',ha='center',fontsize=11,fontweight='bold')
    c=outputs['channel_summary'].sort_values('articles'); ax[1].barh(c.channel,c.high_share_rate*100,color='#4c829f');ax[1].set_title('B. Observed high-share prevalence by channel',loc='left',fontsize=11,fontweight='bold');ax[1].set_xlabel('High-share rate (%)');ax[1].axvline(base*100,color='#087d83',linestyle='--',linewidth=1.8,label='Overall holdout');ax[1].legend(loc='lower right',frameon=False,fontsize=8)
    fig.suptitle('News Engagement Analytics | Chronological holdout',x=.065,ha='left',fontsize=18,fontweight='bold',color='#162a3a');fig.text(.065,.91,f'Public historical Mashable data • {len(test):,} holdout articles • High-share threshold: {threshold:,.0f} shares',fontsize=10,color='#536575');fig.text(.065,.035,f'Offline precision lift vs expected random selection: {(precision/base-1)*100:+.1f}% (not observed engagement growth or employer results).  Source: UCI DOI 10.24432/C5NS3V.',fontsize=9,color='#536575');fig.tight_layout(rect=[.045,.085,.985,.88]);fig.savefig(OUT/'dashboard.png',dpi=145,bbox_inches='tight',facecolor=fig.get_facecolor());plt.close(fig)
    with pd.ExcelWriter(OUT/'analytics_workbook.xlsx',engine='openpyxl') as writer:
        m.to_excel(writer,sheet_name='Model Comparison',index=False);split.to_excel(writer,sheet_name='Data Splits',index=False);coeff.to_excel(writer,sheet_name='Coefficients',index=False)
        for n,t in outputs.items():t.to_excel(writer,sheet_name=n[:23].replace('_',' '),index=False)
        q=pd.DataFrame([{'check':k,'value':v} for k,v in qa.items() if not isinstance(v,dict)]);q.to_excel(writer,sheet_name='Data Quality',index=False)
        from openpyxl.styles import Font,PatternFill,Alignment
        for ws in writer.book.worksheets:
            ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
            for cell in ws[1]:cell.fill=PatternFill('solid',fgColor='162A3A');cell.font=Font(color='FFFFFF',bold=True);cell.alignment=Alignment(wrap_text=True)
            for col in ws.columns:
                letter=col[0].column_letter; ws.column_dimensions[letter].width=min(36,max(14,len(str(col[0].value))+2,max((len(str(x.value)) for x in list(col)[1:35] if x.value is not None),default=0)+2))
    print(json.dumps(summary,indent=2)); print('PASS: chronological splits, disjoint URLs, feature leakage exclusions and SQL reconciliation verified.')
if __name__=='__main__':main()
